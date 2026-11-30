# Pruebas de videos en la RTX

## Marcar y medir los errores

1. Abrir `ANOTAR_VIDEOS_IA.cmd` en la raíz del proyecto. Se abre una página local;
   los archivos no salen de la computadora. Elegir los MP4 de las carpetas de evaluación.
2. Reproducir cada archivo completo. Marcar inicio y fin de cada contacto agresivo
   con los botones, o escribir los segundos y pulsar «Agregar intervalo». Puede haber
   varias peleas en un video. No consultar las puntuaciones antes de marcar.
3. Confirmar «Revisé el video completo». Si es totalmente normal, confirmar sin
   agregar intervalos. Si hay dudas o falta revisar un tramo, dejarlo pendiente.
4. Pulsar «Guardar marcas» y conservar `anotaciones-ia.json` en Descargas. Para
   continuar otro día, seleccionar los mismos videos y cargar las marcas anteriores.
5. Si hay videos nuevos, ejecutar `PROBAR_VIDEOS_IA.cmd`. Después abrir
   `EVALUAR_ANOTACIONES_IA.cmd`: usa el archivo de marcas más reciente de Descargas
   y el reporte de benchmark más reciente. Las marcas y el video analizado deben
   tener el mismo SHA-256, por lo que se debe anotar el MP4 convertido, no el MPG original.

El informe compara 0,50, 0,65, 0,75 y 0,85. Una ventana es positiva si al menos
la mitad coincide con intervalos de pelea; si no coincide nada, es negativa.
Las demás son ventanas de borde y se excluyen de la matriz. Un evento es detectado
por la regla temporal si la segunda de dos ventanas contiguas altas toca el evento.
Si falta cobertura completa de un evento, se informa como no evaluable. Esto no
reproduce cooldown, captura en vivo, red ni caducidad de sesión; los pares altos
normales no equivalen a incidentes únicos. Los videos pendientes no se evalúan.

Incluir grabaciones normales de caminar, correr, abrazarse y jugar, con perspectiva
parecida a la cámara prevista. Usar intervalos completos y mantener separados los
videos de desarrollo y los reservados para evaluación final.

Para comparar predicciones de otro modelo sobre los mismos archivos y marcas:

```powershell
.\vision\.venv-rtx\Scripts\python.exe vision/evaluate_annotations.py --annotations "C:\ruta\anotaciones-ia.json" --reports "C:\ruta\modelo-a\report.json" "C:\ruta\modelo-b\report.json" --open-report
```

Cada reporte debe incluir `files` con `path` y `sha256`, y `windows` con `video`,
`status=scored`, `variant=linear_jpeg75`, `start_seconds`, `end_seconds` y `score`.
Incluir `model`, `weights_sha256` y `revision` para identificar las predicciones.
Esta herramienta compara resultados: no descarga ni ejecuta un segundo modelo.
No comparar como equivalentes reportes con distintos archivos o cobertura.

## Medir velocidad y obtener predicciones

Ejecutar `PROBAR_VIDEOS_IA.cmd` desde la raíz del proyecto, o el acceso directo
«Trujillo 360 - Probar videos IA» del escritorio de la RTX. Requiere el entorno
`vision/.venv-rtx` y los pesos ya instalados. No necesita una sesión del celular.
No envía candidatos al backend ni genera reportes en el mapa.

Para agregar videos, copiarlos en la RTX a estas carpetas:

- `vision/data/evaluation/normal`: caminar, correr, abrazos, juegos y otras actividades normales.
- `vision/data/evaluation/forcejeo`: forcejeos simulados.
- `vision/data/evaluation/sin_etiqueta`: clips pendientes de clasificar.

Admite MP4, AVI, MOV, MKV y WEBM. Usar clips de al menos 12 segundos, con
8 FPS o más; preferir el archivo original del celular. El programa procesa ventanas
completas de cuatro segundos y omite el tramo final incompleto. No rellena imágenes
ni estira clips cortos. La etiqueta de carpeta corresponde al clip completo, no
a intervalos de agresión anotados: un clip mixto necesita anotación temporal para
medir detección de eventos. Separar las grabaciones usadas para ajustar el modelo
de las utilizadas para evaluación final.

Cada ejecución abre un informe HTML y guarda los detalles en JSON bajo
`vision/outputs/benchmark-.../`. Videos, pesos y resultados están excluidos de Git.
Los tres ejemplos públicos del manifiesto solo están disponibles en esta RTX;
en otra instalación pueden aparecer como `missing_file`. Eso no impide analizar
las grabaciones locales de las carpetas indicadas.

## Qué mide

Usa el modelo y los pesos fijados de la cámara, comprueba su SHA-256 y realiza
tres calentamientos antes de medir. Cada ventana aporta 32 imágenes distribuidas
en sus cuatro segundos. Compara redimensionado AREA y LINEAR, con y sin JPEG
de calidad 75, sobre exactamente las mismas imágenes. LINEAR con JPEG aproxima
la preparación del celular; no reproduce exactamente el navegador ni su captura.

La mediana y el percentil 95 de inferencia incluyen sincronización CUDA, con la
entrada ya en GPU. El tiempo de preparación incluye resize, JPEG cuando aplica,
tensor y transferencia a GPU. No incluye decodificación del archivo, captura,
red ni backend. Por defecto repite cinco veces cada entrada; esas repeticiones
no son videos independientes. El servicio de cámara puede compartir la GPU.
No permite calcular cuántas cámaras soportará el sistema en producción.

## Primera ejecución: 30 de noviembre de 2026

RTX 4060 Laptop, PyTorch 2.10.0+cu130. Resultados LINEAR + JPEG 75:

| Ejemplo | Ventanas completas | Puntuación | Mediana de inferencia |
| --- | ---: | ---: | ---: |
| Pelea UCF | 1 | 0,565 | 143,8 ms |
| Tiro con arco PyTorch, sin agresión física | 2 | 0,037–0,051 | 143,1 ms |
| Actividad normal UCF | 0 | Omitido: 5 FPS | No medido |

Con el umbral actual de 0,85, ninguna ventana superó el umbral, incluida la
ventana de pelea. Además, una sola ventana no prueba la regla del backend de
dos puntuaciones altas consecutivas. La muestra no permite estimar precisión,
sensibilidad ni frecuencia de falsas alarmas. Las puntuaciones no son probabilidades
calibradas. No reducir el umbral para aprobar este único ejemplo: primero reunir
más grabaciones representativas, anotar intervalos y evaluar por separado.

El ejemplo de pelea tiene una cola de 3,1 segundos omitida; el ejemplo deportivo
tiene una cola de unos dos segundos omitida. Los GIF no conservan necesariamente
el ritmo del video original. Se desconoce si estos ejemplos coinciden con datos
de entrenamiento, por lo que no constituyen validación independiente.

Fuentes: [ejemplo de pelea UCF](https://www.crcv.ucf.edu/projects/real-world/fighting.gif),
[ejemplo normal UCF](https://www.crcv.ucf.edu/projects/real-world/normal.gif),
[video de ejemplo de PyTorch](https://pytorch.org/hub/facebookresearch_pytorchvideo_slowfast/).
El tiro con arco es un ejemplo de actividad sin agresión; no evalúa detección
de armas, que este modelo no implementa.

## Verificación de la herramienta

Desde la raíz:

```powershell
.\vision\.venv-rtx\Scripts\python.exe -m pytest vision/test_benchmark_videos.py -q
.\vision\.venv-rtx\Scripts\python.exe -m pytest vision/test_evaluate_annotations.py -q
```

Los controles cubren omisión de videos con pocos FPS, muestreo temporal,
ventanas incompletas, resumen numérico, conversión de color y escape del HTML.
