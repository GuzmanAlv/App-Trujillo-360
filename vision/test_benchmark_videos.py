import cv2
import numpy as np
import pytest
from benchmark_videos import prepare, sample_windows, summarize, render_report


def make_video(path, fps, frames):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'MJPG'), fps, (16,16))
    assert writer.isOpened()
    for index in range(frames):
        writer.write(np.full((16,16,3), index, dtype=np.uint8))
    writer.release()


def test_low_fps_is_omitted_not_reported_as_negative(tmp_path):
    path = tmp_path/'slow.avi'
    make_video(path, 5, 20)
    [(info, frames)] = list(sample_windows(path))
    assert info['status'] == 'low_fps' and frames is None
    assert summarize([{'video': 'slow.avi', **info}], .85) == []


def test_uniform_samples_span_full_window_and_partial_is_not_stretched(tmp_path):
    path = tmp_path/'sample.avi'
    make_video(path, 30, 180)
    full, partial = list(sample_windows(path))
    info, frames = full
    assert info['status'] == 'scored' and len(frames) == 32
    assert frames[-1].mean() - frames[0].mean() > 100
    assert info['start_seconds'] == 0 and info['end_seconds'] == 4
    assert partial[0]['status'] == 'partial_window' and partial[1] is None


def test_summary_counts_threshold_inclusively_and_excludes_skips():
    rows = [dict(video='clip', variant='area_raw', score=.85, inference_ms=[10,20], preprocess_ms=3),
            dict(video='clip', variant='area_raw', score=.84, inference_ms=[30,40], preprocess_ms=5),
            dict(video='clip', status='partial_window')]
    [result] = summarize(rows, .85)
    assert result['windows'] == 2 and result['windows_above_threshold'] == 1
    assert result['inference_p50_ms'] == 25
    assert result['inference_p95_ms'] == pytest.approx(38.5)


def test_preparation_preserves_rgb_order_and_normalization():
    red = np.zeros((16,16,3), dtype=np.uint8)
    red[:,:,2] = 255
    tensor = prepare([red]*32, 'area_raw')
    assert tensor.shape == (1,3,32,224,224)
    assert tensor[0,0,0,0,0].item() == pytest.approx((1-.45)/.225)
    assert tensor[0,2,0,0,0].item() == pytest.approx(-.45/.225)


def test_report_escapes_names_and_labels_omissions():
    report = dict(summary=[], windows=[dict(video='<script>bad</script>', status='low_fps')],
                  date_lima='test', gpu='GPU', threshold=.85, peak_allocated_mib=123)
    output = render_report(report)
    assert '<script>bad</script>' not in output
    assert '&lt;script&gt;' in output and 'low_fps' in output
