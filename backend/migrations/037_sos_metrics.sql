-- Operator-only, server-clock SOS measurements. No citizen identity or location is returned.
CREATE FUNCTION trujillo.operator_sos_metrics(p_limit integer DEFAULT 100) RETURNS SETOF jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
BEGIN
 PERFORM trujillo.current_actor(true);
 IF p_limit < 1 OR p_limit > 500 THEN
  RAISE EXCEPTION 'Límite inválido' USING ERRCODE='22023';
 END IF;
 RETURN QUERY
 SELECT jsonb_build_object(
  'sos_id',h.id,'received_at',h.received_at,
  'first_response_at',first_response.at,
  'arrival_at',arrival.at,'resolution_at',resolution.at,
  'response_seconds',CASE WHEN first_response.at IS NOT NULL THEN extract(epoch FROM first_response.at-h.received_at)::integer END,
  'arrival_seconds',CASE WHEN arrival.at IS NOT NULL THEN extract(epoch FROM arrival.at-h.received_at)::integer END,
  'resolution_seconds',CASE WHEN resolution.at IS NOT NULL THEN extract(epoch FROM resolution.at-h.received_at)::integer END
 )
 FROM trujillo.help_requests h
 LEFT JOIN LATERAL (
  SELECT min(e.created_at) AS at FROM trujillo.help_events e
  JOIN trujillo.users u ON u.id=e.actor_id
  WHERE e.request_id=h.id AND e.stage='En revisión' AND u.role IN ('operator','admin')
 ) first_response ON true
 LEFT JOIN LATERAL (
  SELECT min(e.created_at) AS at FROM trujillo.sos_case_events e
  WHERE e.case_id=h.id AND e.payload->>'action'='on_scene'
 ) arrival ON true
 LEFT JOIN LATERAL (
  SELECT min(e.created_at) AS at FROM trujillo.sos_case_events e
  WHERE e.case_id=h.id AND e.payload->>'action'='resolve'
 ) resolution ON true
 WHERE h.source='sos'
 ORDER BY h.received_at DESC,h.id DESC LIMIT p_limit;
END; $$;
REVOKE ALL ON FUNCTION trujillo.operator_sos_metrics(integer) FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION trujillo.operator_sos_metrics(integer) TO trujillo_api;
