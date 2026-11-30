"""Evaluate saved offline scores against human intervals; never contacts the API."""
import argparse
from datetime import datetime
import hashlib
import html
import json
import math
from pathlib import Path
import re
from uuid import uuid4
import webbrowser

ROOT = Path(__file__).resolve().parent


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_annotations(data):
    if data.get('schema_version') != 1 or not isinstance(data.get('videos'), list):
        raise ValueError('Formato de anotaciones no admitido')
    reviewed = {}
    for item in data['videos']:
        if item.get('reviewed') is not True:
            continue
        sha = item.get('sha256', '')
        duration = item.get('duration_seconds')
        events = item.get('events')
        if not isinstance(sha, str) or not re.fullmatch('[0-9a-f]{64}', sha) or sha in reviewed:
            raise ValueError('Identificador de video inválido o repetido')
        if not number(duration) or duration <= 0 or not isinstance(events, list):
            raise ValueError('Duración o marcas inválidas')
        for event in events:
            if (not isinstance(event, list) or len(event) != 2 or
                    not all(number(x) for x in event) or not 0 <= event[0] < event[1] <= duration + .05):
                raise ValueError('Intervalo fuera del video o no válido')
        events = sorted(events)
        if any(a[1] > b[0] for a, b in zip(events, events[1:])):
            raise ValueError('Los intervalos no deben superponerse')
        reviewed[sha] = {**item, 'events': events}
    if not reviewed:
        raise ValueError('Todavía no hay videos revisados por completo. Marca y guarda al menos uno.')
    return reviewed


def overlap(a, b):
    return max(0, min(a[1], b[1]) - max(a[0], b[0]))


def covered(event, spans):
    cursor = event[0]
    for a, b in sorted(spans):
        if a > cursor + .01:
            break
        if b >= cursor:
            cursor = b
        if cursor >= event[1] - .01:
            return True
    return False


def evaluate(report, annotations, thresholds=(.5, .65, .75, .85), variant='linear_jpeg75'):
    by_name = {item['path']: item.get('sha256') for item in report['files']}
    matched = {}
    for row in report['windows']:
        if row.get('status') != 'scored' or row.get('variant') != variant:
            continue
        sha = by_name.get(row['video'])
        if sha not in annotations:
            continue
        a, b, score = row.get('start_seconds'), row.get('end_seconds'), row.get('score')
        if (not all(number(x) for x in (a, b, score)) or not 0 <= a < b or not 0 <= score <= 1 or
                b > annotations[sha]['duration_seconds'] + .1):
            raise ValueError('Predicción inválida o duración distinta de las marcas')
        matched.setdefault(sha, []).append(row)
    results = []
    for threshold in thresholds:
        if not number(threshold) or not 0 <= threshold <= 1:
            raise ValueError('Umbral inválido')
        counts = dict(tp=0, fn=0, fp=0, tn=0, boundary_windows=0,
                      events_detected=0, events_missed=0, events_unscored=0,
                      negative_trigger_pairs=0)
        for sha, rows in matched.items():
            rows = sorted(rows, key=lambda x: x['start_seconds'])
            spans = [(x['start_seconds'], x['end_seconds']) for x in rows]
            if any(a[1] > b[0] + .01 for a, b in zip(spans, spans[1:])):
                raise ValueError('La evaluación actual requiere ventanas sin superposición')
            events = annotations[sha]['events']
            triggers = []
            for previous, current in zip(rows, rows[1:]):
                if (previous['score'] >= threshold and current['score'] >= threshold and
                        abs(previous['end_seconds'] - current['start_seconds']) < .05):
                    triggers.append((current['start_seconds'], current['end_seconds']))
            for row, span in zip(rows, spans):
                amount = sum(overlap(span, event) for event in events)
                high = row['score'] >= threshold
                if amount == 0:
                    counts['fp' if high else 'tn'] += 1
                elif amount >= (span[1] - span[0]) / 2 - 1e-8:
                    counts['tp' if high else 'fn'] += 1
                else:
                    counts['boundary_windows'] += 1
            for event in events:
                if not covered(event, spans):
                    counts['events_unscored'] += 1
                elif any(overlap(event, trigger) > 0 for trigger in triggers):
                    counts['events_detected'] += 1
                else:
                    counts['events_missed'] += 1
            counts['negative_trigger_pairs'] += sum(
                not any(overlap(trigger, event) > 0 for event in events) for trigger in triggers)
        positive = counts['tp'] + counts['fn']
        negative = counts['fp'] + counts['tn']
        results.append({'threshold': threshold, **counts,
                        'window_recall': counts['tp']/positive if positive else None,
                        'window_false_positive_rate': counts['fp']/negative if negative else None})
    return {'matched_videos': len(matched), 'unmatched_annotations': [x['name'] for sha, x in annotations.items() if sha not in matched],
            'matched_names': [annotations[sha]['name'] for sha in matched], 'thresholds': results}


def render_report(comparisons):
    blocks = []
    for item in comparisons:
        result = item['result']
        rows = ''.join('<tr>' + ''.join(f'<td>{html.escape(str(value))}</td>' for value in (
            x['threshold'], x['tp'], x['fn'], x['fp'], x['tn'], x['boundary_windows'],
            x['events_detected'], x['events_missed'], x['events_unscored'], x['negative_trigger_pairs'])) + '</tr>'
                       for x in result['thresholds'])
        unmatched = ', '.join(result['unmatched_annotations']) or 'ninguno'
        blocks.append(f'''<section><h2>{html.escape(item['model'])}</h2>
<p>Origen: {html.escape(item['report'])}</p><p>Videos revisados con predicciones: {result['matched_videos']}. Sin predicciones compatibles: {html.escape(unmatched)}.</p>
<div><table><tr><th>Umbral</th><th>Ventanas de pelea altas</th><th>Ventanas de pelea bajas</th><th>Ventanas normales altas</th><th>Ventanas normales bajas</th><th>Ventanas de borde excluidas</th><th>Peleas con par alto</th><th>Peleas sin par alto</th><th>Peleas sin cobertura completa</th><th>Pares altos en tiempo normal</th></tr>{rows}</table></div></section>''')
    return '''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Evaluación anotada · Trujillo 360</title>
<style>body{font:16px system-ui;color:#18343e;margin:28px}section{margin:24px 0}div{overflow:auto}table{border-collapse:collapse}th,td{padding:12px;border:1px solid #bcc}th{background:#def0ef}.notice{padding:16px;background:#fff3d9}</style>
<h1>Evaluación con marcas humanas</h1><p class="notice">Exploración local. Ningún umbral se ha aplicado al backend. No se han creado incidentes. Comparar umbrales sobre estos ejemplos no constituye validación final.</p>
<p>Solo se usan videos marcados como completamente revisados y cuyo SHA-256 coincide con el archivo analizado. Variante: linear_jpeg75. Una ventana es de pelea si al menos la mitad de su duración coincide con las marcas. Es normal si no tiene contacto con ninguna marca; las ventanas de borde restantes se excluyen de la matriz.</p>
<p>Para contar una pelea con par alto se exigen dos ventanas contiguas sobre el umbral y que la segunda toque el intervalo marcado. Si no hay cobertura completa del evento, se informa sin evaluar. Es una aproximación offline a la regla de dos ventanas: no reproduce captura, red, caducidad de sesión ni cooldown. Los pares altos en tiempo normal no equivalen a incidentes únicos.</p>
<p>Los videos pendientes, tramos finales omitidos y archivos sin predicciones no son aciertos. Si falta algún grupo o hay pocos ejemplos, no se puede concluir precisión global. Al comparar modelos, usar los mismos videos y marcas; revisar cobertura antes de comparar cifras. Reservar videos nuevos para la evaluación final.</p>''' + ''.join(blocks) + '</html>'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--annotations', type=Path)
    parser.add_argument('--reports', type=Path, nargs='+', help='Reportes JSON de modelos distintos sobre los mismos archivos')
    parser.add_argument('--open-report', action='store_true')
    args = parser.parse_args()
    try:
        path = args.annotations
        if path is None:
            candidates = list((Path.home()/'Downloads').glob('anotaciones-ia*.json'))
            if not candidates:
                raise ValueError('Abre ANOTAR_VIDEOS_IA.cmd y guarda las marcas en Descargas primero.')
            path = max(candidates, key=lambda p: p.stat().st_mtime)
        raw = path.read_bytes()
        annotations = validate_annotations(json.loads(raw.decode('utf-8-sig')))
        reports = args.reports
        if reports is None:
            candidates = list((ROOT/'outputs').glob('benchmark-*/report.json'))
            if not candidates:
                raise ValueError('Ejecuta PROBAR_VIDEOS_IA.cmd primero.')
            reports = [max(candidates, key=lambda p: p.stat().st_mtime)]
        comparisons = []
        for source in reports:
            report = json.loads(source.read_text(encoding='utf-8-sig'))
            result = evaluate(report, annotations)
            if not result['matched_videos']:
                raise ValueError(f'{source.name}: ningún video anotado coincide. Ejecuta PROBAR_VIDEOS_IA.cmd con esos archivos.')
            model = str(report.get('model', 'r2plus1d_18')) + ' · pesos ' + str(report.get('weights_sha256', 'sin identificación'))
            comparisons.append({'report': str(source.resolve()), 'model': model, 'result': result})
        destination = ROOT/'outputs'/('evaluation-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid4().hex[:5])
        destination.mkdir(parents=True)
        (destination/'annotations.json').write_bytes(raw)
        (destination/'evaluation.json').write_text(json.dumps({'annotations_sha256': hashlib.sha256(raw).hexdigest(),
            'comparisons': comparisons, 'remote_cases_created': False, 'validated_for_deployment': False}, ensure_ascii=False, indent=2),encoding='utf-8')
        page = destination/'evaluation.html'
        page.write_text(render_report(comparisons), encoding='utf-8')
        print(f'Evaluación: {page}')
        if args.open_report:
            webbrowser.open(page.as_uri())
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f'No se pudo evaluar: {error}\n')


if __name__ == '__main__':
    main()
