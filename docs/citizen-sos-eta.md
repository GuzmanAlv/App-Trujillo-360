# Llegada aproximada en el SOS ciudadano

El operador calcula la ruta con Google Routes. El backend guarda únicamente su duración y la fecha del cálculo para el SOS asignado. El ciudadano propietario ve los minutos restantes en su caso y en la tarjeta del mapa mientras la unidad está en camino. El estimado desaparece cuando caduca, cambia la asignación o finaliza la atención.

Para activar esta versión, aplica la migración 038 antes de desplegar el backend:

```powershell
cd backend
.\.venv\Scripts\python.exe migrate_citizen_sos_eta.py
.\.venv\Scripts\python.exe migrate_citizen_sos_eta.py --apply
```

Después despliega el backend e instala la app nueva. `/ready` debe devolver `citizen_sos_eta_version: 1`. Si Google Routes no devuelve una ruta, no se muestra un tiempo inventado.
