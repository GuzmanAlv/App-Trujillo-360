"""Offline timing and preprocessing sensitivity test; never contacts the backend."""
import argparse
from datetime import datetime, timezone, timedelta
import hashlib
import html
import json
import math
from pathlib import Path
import statistics
import time
from uuid import uuid4
import webbrowser

import cv2
import numpy as np
import torch
from analyze_video import load_model, tensor_from_frames, MODEL_REVISION
from simulation_camera import EXPECTED_WEIGHTS_SHA256

ROOT = Path(__file__).resolve().parent
VARIANTS = ('area_raw', 'area_jpeg75', 'linear_raw', 'linear_jpeg75')


def prepare(frames, variant):
    method = cv2.INTER_AREA if variant.startswith('area') else cv2.INTER_LINEAR
    prepared = []
    for frame in frames:
        resized = cv2.resize(frame, (224, 224), interpolation=method)
        if variant.endswith('jpeg75'):
            ok, encoded = cv2.imencode('.jpg', resized, [cv2.IMWRITE_JPEG_QUALITY, 75])
            if not ok:
                raise ValueError('No se pudo codificar el fotograma')
            resized = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
        prepared.append(cv2.cvtColor(resized, cv2.COLOR_BGR2RGB))
    return tensor_from_frames(prepared)


def sample_windows(path, seconds=4):
    """Keep at most 32 source frames; don't invent frames or stretch short videos."""
    capture = cv2.VideoCapture(str(path))
    try:
        if not capture.isOpened():
            raise ValueError(f'No se pudo abrir {path.name}')
        fps = capture.get(cv2.CAP_PROP_FPS)
        if not math.isfinite(fps) or not 1 <= fps <= 240:
            raise ValueError('FPS inválidos (admitidos: 1–240)')
        count = round(fps * seconds)
        if count < 32:
            yield {'status': 'low_fps', 'fps': fps, 'frames_per_window': count}, None
            return
        targets = set(np.linspace(0, count-1, 32).astype(int).tolist())
        frames, position, window_index = [], 0, 0
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            if position in targets:
                if frame.nbytes * 32 > 256 * 1024 * 1024:
                    raise ValueError('Resolución demasiado grande para esta prueba (máximo 256 MiB por secuencia)')
                frames.append(frame)
            position += 1
            if position == count:
                yield {'status': 'scored', 'fps': fps, 'start_seconds': window_index*count/fps,
                       'end_seconds': (window_index+1)*count/fps}, frames
                position, frames, window_index = 0, [], window_index+1
        if position:
            yield {'status': 'partial_window', 'fps': fps, 'start_seconds': window_index*count/fps,
                   'end_seconds': (window_index*count+position)/fps, 'source_frames': position}, None
    finally:
        capture.release()


def summarize(rows, threshold):
    summaries = []
    for name in sorted({row['video'] for row in rows}):
        for variant in VARIANTS:
            values = [row for row in rows if row['video'] == name and row.get('variant') == variant]
            if not values:
                continue
            times = [ms for row in values for ms in row['inference_ms']]
            scores = [row['score'] for row in values]
            summaries.append({'video': name, 'label': values[0].get('label', 'sin_etiqueta'), 'variant': variant, 'windows': len(values),
                'score_min': min(scores), 'score_max': max(scores),
                'windows_above_threshold': sum(value >= threshold for value in scores),
                'inference_p50_ms': statistics.median(times),
                'inference_p95_ms': float(np.percentile(times, 95)),
                'preprocess_p50_ms': statistics.median(row['preprocess_ms'] for row in values)})
    return summaries


def render_report(report):
    rows = ''.join('<tr>'+''.join(f'<td>{html.escape(str(value))}</td>' for value in (
        row['video'], row['label'], row['variant'], row['windows'], f"{row['score_min']:.3f}–{row['score_max']:.3f}",
        row['windows_above_threshold'], f"{row['inference_p50_ms']:.1f}", f"{row['inference_p95_ms']:.1f}",
        f"{row['preprocess_p50_ms']:.1f}"))+'</tr>' for row in report['summary'])
    skips = ''.join(f"<li>{html.escape(row['video'])}: {html.escape(row['status'])}</li>"
                    for row in report['windows'] if row['status'] != 'scored')
    return f'''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Prueba de videos · Trujillo 360</title><style>body{{font:16px system-ui;margin:28px;color:#18343e}}table{{border-collapse:collapse;width:100%}}th,td{{padding:12px;border:1px solid #cddadd;text-align:left}}th{{background:#def0ef}}.notice{{padding:18px;background:#fff3d9}}.table{{overflow:auto}}</style>
<h1>Prueba exploratoria de videos</h1><p>{html.escape(report['date_lima'])} · {html.escape(report['gpu'])}</p>
<p class="notice">Esta muestra no permite estimar precisión ni capacidad de cámaras. Las puntuaciones no son probabilidades calibradas. No se enviaron candidatos a Render.</p>
<p>Umbral de comparación: {report['threshold']}. Inferencia p50/p95: modelo con entrada ya en GPU y sincronización; excluye captura, red y backend. Preparación: resize, JPEG cuando corresponde, tensor y transferencia. Modelo previamente calentado.</p>
<div class="table"><table><tr><th>Video</th><th>Etiqueta del clip</th><th>Preparación</th><th>Ventanas</th><th>Puntuación</th><th>Sobre umbral</th><th>p50 GPU (ms)</th><th>p95 GPU (ms)</th><th>Preparación (ms)</th></tr>{rows}</table></div>
<h2>Ventanas omitidas</h2><ul>{skips}</ul><p>low_fps: menos de 32 imágenes en 4 segundos. partial_window: tramo final menor de 4 segundos. Las omisiones no cuentan como aciertos.</p>
<h2>Cómo interpretarlo</h2><p>area_raw corresponde al resize del analizador offline. linear_jpeg75 aproxima resize y compresión del celular; no reproduce exactamente canvas ni la captura real. No compara redes ni dispositivos físicos. Las variantes usan la misma secuencia temporal.</p>
<p>Una ventana alta no equivale a crear un caso: el backend requiere dos consecutivas y aplica un intervalo de espera. Los ejemplos cortos no prueban por sí solos ese flujo.</p>
<p>Memoria máxima asignada por PyTorch: {report['peak_allocated_mib']:.0f} MiB; no es el consumo total del equipo. El servicio de cámara puede estar usando la GPU simultáneamente.</p>
<p>Para evaluar falsas alarmas y eventos omitidos, añadir más grabaciones independientes, negativas difíciles e intervalos etiquetados. Mantener un conjunto separado para evaluación final.</p></html>'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, default=ROOT/'evaluation_examples.json')
    parser.add_argument('--repeats', type=int, default=5)
    parser.add_argument('--threshold', type=float, default=.50,
                        help='Umbral exploratorio local; no modifica la configuración del backend')
    parser.add_argument('--open-report', action='store_true')
    args = parser.parse_args()
    if not 2 <= args.repeats <= 30 or not math.isfinite(args.threshold) or not 0 <= args.threshold <= 1:
        parser.error('Repeticiones: 2–30; umbral: 0–1')
    if not torch.cuda.is_available():
        parser.error('Esta prueba requiere la RTX. Ejecuta check_gpu.py.')
    manifest = json.loads(args.manifest.read_text(encoding='utf-8-sig'))
    entries = list(manifest['videos'])
    # For the default test, include files the user has sorted into labelled folders.
    if args.manifest.resolve() == (ROOT/'evaluation_examples.json').resolve():
        for label in ('normal', 'forcejeo', 'sin_etiqueta'):
            folder = ROOT/'data/evaluation'/label
            for path in sorted(folder.rglob('*')) if folder.exists() else []:
                if path.is_file() and path.suffix.lower() in ('.mp4', '.avi', '.mov', '.mkv', '.webm'):
                    entries.append({'path': path.relative_to(ROOT).as_posix(), 'label': label,
                                    'source': 'Grabación local; etiqueta indicada por la carpeta del usuario'})
    weights = ROOT/'weights/r2plus1d_best.pt'
    with weights.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if digest != EXPECTED_WEIGHTS_SHA256:
        parser.error('Pesos distintos del modelo fijado')
    torch.set_num_threads(2)
    start = time.perf_counter()
    device = torch.device('cuda:0')
    model = load_model(weights, device)
    load_seconds = time.perf_counter()-start
    rows, files = [], []
    with torch.inference_mode():
        warmup = torch.zeros((1,3,32,224,224), device=device)
        for _ in range(3):
            model(warmup)
        torch.cuda.synchronize()
        del warmup
        torch.cuda.reset_peak_memory_stats()
        for item in entries:
            path = ROOT/item['path']
            video_id = item['path']
            if not path.is_file():
                rows.append({'video': video_id, 'status': 'missing_file'})
                continue
            with path.open('rb') as stream:
                sha = hashlib.file_digest(stream, 'sha256').hexdigest()
            files.append({**item, 'sha256': sha})
            print(f'Procesando {path.name}', flush=True)
            for metadata, frames in sample_windows(path):
                if frames is None:
                    rows.append({'video': video_id, **metadata})
                    continue
                for variant in VARIANTS:
                    tick = time.perf_counter()
                    inputs = prepare(frames, variant).to(device)
                    torch.cuda.synchronize()
                    preprocess_ms = (time.perf_counter()-tick)*1000
                    times, scores = [], []
                    for _ in range(args.repeats):
                        torch.cuda.synchronize()
                        tick = time.perf_counter()
                        score = model(inputs).softmax(dim=1)[0,1].item()
                        torch.cuda.synchronize()
                        times.append((time.perf_counter()-tick)*1000)
                        if not math.isfinite(score):
                            raise ValueError('Salida del modelo no finita')
                        scores.append(score)
                    rows.append({'video': video_id, 'label': item.get('label', 'sin_etiqueta'),
                        **metadata, 'variant': variant, 'score': statistics.mean(scores),
                        'inference_ms': times, 'preprocess_ms': preprocess_ms})
                    del inputs
    date = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=-5)))
    report = {'date_lima': date.isoformat(), 'gpu': torch.cuda.get_device_name(0),
        'torch': torch.__version__, 'revision': MODEL_REVISION, 'weights_sha256': digest,
        'threshold': args.threshold, 'repeats': args.repeats, 'model_load_seconds': load_seconds,
        'files': files, 'notes': manifest.get('notes'), 'window_seconds': 4,
        'peak_allocated_mib': torch.cuda.max_memory_allocated()/1024**2,
        'remote_cases_created': False, 'validated_for_deployment': False, 'windows': rows,
        'summary': summarize(rows, args.threshold)}
    destination = ROOT/'outputs'/('benchmark-'+date.strftime('%Y%m%d-%H%M%S')+'-'+uuid4().hex[:5])
    destination.mkdir(parents=True)
    (destination/'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    page = destination/'report.html'
    page.write_text(render_report(report), encoding='utf-8')
    print(f'Resultados: {page}', flush=True)
    print(json.dumps(report['summary'], ensure_ascii=False), flush=True)
    if args.open_report:
        webbrowser.open(page.as_uri())


if __name__ == '__main__':
    main()
