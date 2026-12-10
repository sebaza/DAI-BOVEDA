import numpy as np
import pandas as pd
import pytest


def test_same_semester_calibrator_ignores_target_and_future_labels_and_skips_gaps():
    from evaluation.candidate_protocol import seasonal_predictions
    periods = np.repeat([202210, 202310, 202410, 202520], 4)
    y = np.tile([0, 0, 0, 1], 4)
    p = np.full(16, 0.5)
    a, _ = seasonal_predictions(periods, y, p)
    y[8:] = 1
    b, _ = seasonal_predictions(periods, y, p)
    assert np.allclose(a[8:12], .25) and np.array_equal(a[8:12], b[8:12])
    assert np.isnan(a[:4]).all() and np.isnan(a[-4:]).all()


def test_archived_predictions_have_exact_id_coverage():
    from evaluation.candidate_protocol import align
    frame = pd.DataFrame({"intento_id": [2, 1]})
    assert align(frame, [1, 2]).intento_id.tolist() == [1, 2]
    for ids in ([1], [1, 1], [1, 3]):
        with pytest.raises(ValueError):
            align(frame, ids)


def test_event_counts_do_not_overflow_int8():
    from evaluation.candidate_protocol import scores
    y = np.tile([0, 1], 300).astype("int8")
    assert scores(y, np.full(len(y), .5))["events"] == 300


@pytest.mark.parametrize("value", [0, 1])
def test_single_class_metric_is_json_safe_without_a_fake_ranking(value):
    import json
    from evaluation.candidate_protocol import scores
    r = scores(np.full(20, value), np.full(20, .5))
    assert r["ap"] is None and r["roc_auc"] is None
    assert r["recall_10"] is None and r["precision_10"] is None
    assert r["brier"] == .25 and r["expected_over_observed"] == (.5 if value else None)
    json.dumps(r, allow_nan=False)


def test_maturity_embargo_excludes_labels_arriving_at_or_after_next_first_cut():
    from evaluation.candidate_protocol import mature_before
    rows = pd.DataFrame({"periodo_horizonte": ["202110", "202120", "202210"]})
    target = pd.DataFrame({"periodo_corte": ["202210", "202120"]})
    assert mature_before(rows, target).index.tolist() == [0]
    with pytest.raises(ValueError):
        mature_before(rows.iloc[1:], target)
