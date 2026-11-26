"""Kiểm thử các độ đo của bước 18 (so với scikit-learn và với ví dụ tính tay)."""
import numpy as np
import pytest
from sklearn.metrics import (average_precision_score, brier_score_loss, f1_score, log_loss as sk_log_loss,
                             precision_score, recall_score, roc_auc_score)

from xai_football import evaluation as ev


@pytest.fixture
def scores():
    rng = np.random.default_rng(0)
    y = (rng.random(600) < 0.2).astype(float)
    s = np.round(0.3 * y + rng.random(600) * 0.8, 2)          # làm tròn để có nhiều điểm bằng nhau
    return y, np.clip(s, 0, 1)


def test_auc_and_ap_match_sklearn(scores):
    y, s = scores
    assert ev.auc_roc(y, s) == pytest.approx(roc_auc_score(y, s), abs=1e-12)
    assert ev.average_precision(y, s) == pytest.approx(average_precision_score(y, s), abs=1e-12)


def test_single_class_is_nan():
    assert np.isnan(ev.auc_roc([0, 0, 0], [0.1, 0.2, 0.3]))
    assert np.isnan(ev.average_precision([0, 0], [0.1, 0.2]))


def test_brier_logloss_match_sklearn(scores):
    y, s = scores
    p = np.clip(s, 0.01, 0.99)
    assert ev.brier(y, p) == pytest.approx(brier_score_loss(y, p), abs=1e-12)
    assert ev.log_loss(y, p) == pytest.approx(sk_log_loss(y, p), abs=1e-9)


def test_threshold_metrics_match_sklearn(scores):
    y, s = scores
    m = ev.threshold_metrics(y, s, 0.55)
    pred = (s >= 0.55).astype(int)
    assert m["precision"] == pytest.approx(precision_score(y, pred))
    assert m["recall"] == pytest.approx(recall_score(y, pred))
    assert m["f1"] == pytest.approx(f1_score(y, pred))
    assert m["tp"] + m["fp"] + m["tn"] + m["fn"] == len(y)


def test_calibration_hand_example():
    y = np.array([0, 0, 1, 1, 1, 0])
    p = np.array([0.05, 0.05, 0.95, 0.95, 0.55, 0.55])
    bins = ev.calibration_bins(y, p, n_bins=10)
    assert [b["n"] for b in bins] == [2, 0, 0, 0, 0, 2, 0, 0, 0, 2]
    assert bins[5]["frac_pos"] == pytest.approx(0.5)
    # ECE = (2/6)·|0 − 0.05| + (2/6)·|0.5 − 0.55| + (2/6)·|1 − 0.95| = 0.05
    assert ev.expected_calibration_error(y, p, 10) == pytest.approx(0.05)
    assert ev.calibration_bins([1], [1.0], 10)[-1]["n"] == 1          # p = 1 rơi vào khoảng cuối


def test_curves_endpoints_and_area(scores):
    y, s = scores
    roc = ev.roc_points(y, s, max_points=10_000)
    assert (roc["fpr"][0], roc["tpr"][0]) == (0.0, 0.0)
    assert (roc["fpr"][-1], roc["tpr"][-1]) == (1.0, 1.0)
    assert np.trapezoid(roc["tpr"], roc["fpr"]) == pytest.approx(roc_auc_score(y, s), abs=1e-12)
    thin = ev.roc_points(y, s, max_points=20)
    assert len(thin["fpr"]) <= 20 and thin["fpr"][-1] == 1.0
    pr = ev.pr_points(y, s)
    assert pr["recall"][-1] == pytest.approx(1.0)
    assert pr["precision"][-1] == pytest.approx(y.mean())


def test_cluster_bootstrap_resamples_whole_groups():
    groups = np.repeat(np.arange(8), 5)
    seen = []
    out = ev.cluster_bootstrap(groups, lambda idx: (seen.append(idx), len(idx))[1], n_boot=20, seed=1)
    assert out.shape == (20, 1) and np.all(out == 40)            # 8 cụm × 5 mẫu mỗi lần
    for idx in seen:                                             # mỗi cụm xuất hiện trọn vẹn (bội số của 5)
        assert np.all(np.bincount(groups[idx], minlength=8) % 5 == 0)
    again = ev.cluster_bootstrap(groups, lambda idx: float(idx.sum()), n_boot=20, seed=1)
    assert np.array_equal(again, ev.cluster_bootstrap(groups, lambda idx: float(idx.sum()), n_boot=20, seed=1))
