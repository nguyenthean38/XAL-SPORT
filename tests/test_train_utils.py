"""Kiểm thử tiện ích huấn luyện: chọn ngưỡng F1 tối đa và tính metric phân loại."""
import numpy as np
import pytest

from xai_football.models.train_utils import METRIC_NAMES, best_f1_threshold, classification_metrics


def test_best_f1_threshold_small_example():
    # Điểm số tăng dần; nhãn: 0 0 1 0 1 1. Ngưỡng tối ưu nằm giữa 0.4 và 0.6 (bỏ mẫu âm 0.4):
    # dự đoán dương = {0.6? không, 0.3 là dương} ... kiểm tra bằng vét cạn.
    y = np.array([0, 0, 1, 0, 1, 1])
    s = np.array([0.1, 0.2, 0.3, 0.4, 0.6, 0.9])
    thr, f1 = best_f1_threshold(y, s)
    # vét cạn mọi ngưỡng = giá trị điểm số
    best = max(classification_metrics(y, s, t)["f1"] for t in s)
    assert f1 == pytest.approx(best)
    assert classification_metrics(y, s, thr)["f1"] == pytest.approx(best)
    # Với ví dụ này ngưỡng 0.3 cho F1 = 2*0.75*1/(1.75) = 0.857 là tối ưu
    assert thr == pytest.approx(0.3)
    assert f1 == pytest.approx(6 / 7)


def test_best_f1_threshold_perfect_separation():
    y = np.array([0, 0, 0, 1, 1])
    s = np.array([0.05, 0.1, 0.2, 0.8, 0.9])
    thr, f1 = best_f1_threshold(y, s)
    assert f1 == pytest.approx(1.0)
    assert 0.2 < thr <= 0.8


def test_best_f1_threshold_no_positive():
    thr, f1 = best_f1_threshold(np.zeros(4), np.array([0.1, 0.2, 0.3, 0.4]))
    assert thr == 0.5 and f1 == 0.0


def test_classification_metrics_perfect():
    y = np.array([0, 1, 0, 1, 1, 0])
    s = np.array([0.1, 0.9, 0.2, 0.8, 0.7, 0.3])
    m = classification_metrics(y, s, threshold=0.5)
    assert set(m) == set(METRIC_NAMES)
    for k in METRIC_NAMES:
        assert m[k] == pytest.approx(1.0), k


def test_classification_metrics_values():
    y = np.array([0, 0, 1, 1])
    s = np.array([0.2, 0.6, 0.4, 0.9])      # dự đoán tại 0.5: 0 1 0 1 → TP=1 FP=1 FN=1 TN=1
    m = classification_metrics(y, s, 0.5)
    assert m["precision"] == pytest.approx(0.5)
    assert m["recall"] == pytest.approx(0.5)
    assert m["f1"] == pytest.approx(0.5)
    assert m["accuracy"] == pytest.approx(0.5)
    assert m["auc_roc"] == pytest.approx(0.75)   # cặp (0.6, 0.4) xếp sai trong 4 cặp
    assert 0 < m["auc_pr"] <= 1


def test_classification_metrics_one_class_gives_nan_auc():
    m = classification_metrics(np.ones(3), np.array([0.2, 0.7, 0.9]), 0.5)
    assert np.isnan(m["auc_roc"]) and np.isnan(m["auc_pr"])
    assert m["recall"] == pytest.approx(2 / 3)
