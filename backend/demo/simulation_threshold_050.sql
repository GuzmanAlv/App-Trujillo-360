-- University demonstration only. Run in the app database SQL Editor.
-- Changes the existing enabled permission for phone-sim-1; grants no access.
BEGIN;
DO $$
BEGIN
 UPDATE trujillo.sim_camera_permissions
 SET threshold = 0.50
 WHERE camera_id = 'phone-sim-1' AND enabled;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'No existe un permiso habilitado para phone-sim-1 en esta base';
 END IF;
END;
$$;
SELECT camera_id, threshold, enabled
FROM trujillo.sim_camera_permissions
WHERE camera_id = 'phone-sim-1';
COMMIT;
