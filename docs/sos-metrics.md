# Medición de tiempos SOS

El backend calcula métricas con marcas de tiempo del servidor guardadas en PostgreSQL. Una cuenta operadora autorizada consulta `GET /operator/sos-metrics?limit=100` con su token Firebase. El límite admite 1 a 500 casos recientes. La respuesta es privada y no contiene identidad ni ubicación del ciudadano.

Cada fila devuelve `sos_id`, `received_at`, `first_response_at`, `arrival_at`, `resolution_at` y los intervalos `response_seconds`, `arrival_seconds`, `resolution_seconds`. Un valor `null` significa que el paso no está registrado. Todos los intervalos comienzan cuando el servidor recibió el SOS, no cuando se pulsó el botón en el teléfono.

- Primera respuesta: primer evento «En revisión» registrado por un operador. Mide el inicio de la atención, no la llegada física.
- Llegada: primer evento `on_scene` del caso. Puede provenir de la comprobación de GPS o de una acción registrada por el operador; no prueba por sí solo la llegada de una unidad institucional.
- Resolución: primer evento `resolve` del caso. Mide el cierre registrado en la app, no necesariamente el fin del peligro.

Los casos descartados no tienen tiempo de resolución. Las fechas se devuelven con zona horaria; los intervalos se expresan en segundos. Para una exposición, usar SOS ficticios claramente identificados como pruebas y explicar el número de casos medidos. Si se quiere comparar el tiempo manual con el sistema, medir ambos procesos con el mismo punto de inicio y fin.

La migración 037 se comprueba con `python migrate_sos_metrics.py` y se aplica con `python migrate_sos_metrics.py --apply` desde `backend`. Desplegar el backend compatible después de la migración. `/ready` debe mostrar `sos_metrics_version: 1`.
