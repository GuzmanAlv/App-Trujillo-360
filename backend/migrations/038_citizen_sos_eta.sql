-- Share only a fresh travel-time estimate with the owner of an active SOS.
CREATE TABLE trujillo.sos_route_eta (
 case_id uuid PRIMARY KEY REFERENCES trujillo.help_requests(id) ON DELETE CASCADE,
 operator_id uuid NOT NULL REFERENCES trujillo.users(id),
 duration_seconds double precision NOT NULL CHECK (duration_seconds BETWEEN 0 AND 7200),
 calculated_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
ALTER TABLE trujillo.sos_route_eta ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON trujillo.sos_route_eta FROM PUBLIC,anon,authenticated,trujillo_api;

CREATE FUNCTION trujillo.sos_route_eta_save(p_id uuid,p_seconds double precision) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE actor uuid;
BEGIN
 actor:=trujillo.current_actor(true);
 IF p_seconds IS NULL OR p_seconds<0 OR p_seconds>7200 THEN
  RAISE EXCEPTION 'Duración inválida' USING ERRCODE='22023'; END IF;
 IF NOT EXISTS(SELECT 1 FROM trujillo.sos_cases c JOIN trujillo.help_requests h ON h.id=c.id
  WHERE c.id=p_id AND c.operator_id=actor AND c.decision='confirmed' AND c.attention='en_route'
  AND h.stage NOT IN ('Cerrada','Descartada')) THEN
  RAISE EXCEPTION 'Caso no asignado' USING ERRCODE='42501'; END IF;
 INSERT INTO trujillo.sos_route_eta(case_id,operator_id,duration_seconds,calculated_at)
 VALUES(p_id,actor,p_seconds,clock_timestamp())
 ON CONFLICT(case_id) DO UPDATE SET operator_id=EXCLUDED.operator_id,
 duration_seconds=EXCLUDED.duration_seconds,calculated_at=EXCLUDED.calculated_at;
 RETURN jsonb_build_object('saved',true);
END; $$;
REVOKE ALL ON FUNCTION trujillo.sos_route_eta_save(uuid,double precision) FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION trujillo.sos_route_eta_save(uuid,double precision) TO trujillo_api;

ALTER FUNCTION trujillo.citizen_sos_map_cases(uuid) RENAME TO citizen_sos_map_cases_v37;
CREATE FUNCTION trujillo.citizen_sos_map_cases(p_id uuid DEFAULT NULL) RETURNS SETOF jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE r jsonb; eta integer;
BEGIN
 FOR r IN SELECT * FROM trujillo.citizen_sos_map_cases_v37(p_id) LOOP
  eta:=NULL;
  IF r->>'attention'='en_route' AND r->>'assignment_state'='assigned' THEN
   SELECT greatest(1,ceil((e.duration_seconds-extract(epoch FROM (clock_timestamp()-e.calculated_at)))/60)::integer)
   INTO eta FROM trujillo.sos_route_eta e JOIN trujillo.sos_cases c ON c.id=e.case_id
   WHERE e.case_id=(r->>'id')::uuid AND e.operator_id=c.operator_id
   AND c.decision='confirmed' AND c.attention='en_route'
   AND e.calculated_at>clock_timestamp()-interval '3 minutes'
   AND e.calculated_at+make_interval(secs=>e.duration_seconds+60)>clock_timestamp();
  END IF;
  RETURN NEXT r||jsonb_build_object('eta_minutes',eta);
 END LOOP;
END; $$;
REVOKE ALL ON FUNCTION trujillo.citizen_sos_map_cases_v37(uuid),trujillo.citizen_sos_map_cases(uuid)
 FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION trujillo.citizen_sos_map_cases(uuid) TO trujillo_api;
