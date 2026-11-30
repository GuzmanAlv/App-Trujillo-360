import pytest
from evaluate_annotations import evaluate, validate_annotations, render_report

SHA = 'a' * 64


def annotations(events=None, reviewed=True):
    return {'schema_version': 1, 'videos': [{'name': 'clip.mp4', 'sha256': SHA,
        'duration_seconds': 20, 'reviewed': reviewed, 'events': events or []}]}


def report(scores, sha=SHA):
    return {'files': [{'path': 'clip', 'sha256': sha}], 'windows': [
        {'video': 'clip', 'status': 'scored', 'variant': 'linear_jpeg75',
         'start_seconds': i*4, 'end_seconds': (i+1)*4, 'score': score}
        for i, score in enumerate(scores)]}


def test_pending_is_never_treated_as_normal():
    with pytest.raises(ValueError, match='Todavía'):
        validate_annotations(annotations(reviewed=False))


@pytest.mark.parametrize('events', [[[3, 2]], [[0, 22]], [[1, 4], [3, 5]], [[True, 4]]])
def test_bad_intervals_rejected(events):
    with pytest.raises(ValueError):
        validate_annotations(annotations(events))


def test_hash_mismatch_is_not_scored_as_correct():
    result = evaluate(report([.1], 'b'*64), validate_annotations(annotations()))
    assert result['matched_videos'] == 0
    assert result['unmatched_annotations'] == ['clip.mp4']
    assert result['thresholds'][0]['tn'] == 0


def test_event_and_window_rules_and_threshold_boundary():
    result = evaluate(report([.9, .8, .9, .4]), validate_annotations(annotations([[4, 12]])), thresholds=[.8, .85])
    low, high = result['thresholds']
    assert (low['tp'], low['fn'], low['fp'], low['tn']) == (2, 0, 1, 1)
    assert (low['events_detected'], low['events_missed']) == (1, 0)
    assert (high['tp'], high['fn']) == (1, 1)
    assert (high['events_detected'], high['events_missed']) == (0, 1)


def test_boundary_and_uncovered_event_are_excluded():
    result = evaluate(report([.9, .9]), validate_annotations(annotations([[3, 5], [15, 19]])), thresholds=[.85])
    [row] = result['thresholds']
    assert row['boundary_windows'] == 2
    assert row['tp'] == row['fp'] == row['tn'] == row['fn'] == 0
    assert row['events_detected'] == 1 and row['events_unscored'] == 1


def test_gaps_cannot_form_consecutive_pair():
    r = report([.9, .9, .9])
    del r['windows'][1]
    [row] = evaluate(r, validate_annotations(annotations([[8, 12]])), thresholds=[.85])['thresholds']
    assert row['events_detected'] == 0 and row['events_missed'] == 1


def test_normal_pairs_are_not_called_unique_incidents():
    [row] = evaluate(report([.9, .9, .9]), validate_annotations(annotations()), thresholds=[.85])['thresholds']
    assert row['fp'] == 3 and row['negative_trigger_pairs'] == 2
    assert row['window_recall'] is None


def test_html_escapes_names_and_model():
    result = evaluate(report([.1]), validate_annotations(annotations()))
    output = render_report([{'model': '<script>bad</script>', 'report': '<file>', 'result': result}])
    assert '<script>' not in output and '&lt;script&gt;' in output
