"""Độ đo cho kiểm thử trên giải ngoài: phân loại (AUC, độ hiệu chỉnh, ma trận nhầm lẫn), đường cong ROC / PR rút gọn
và khoảng tin cậy bootstrap THEO TRẬN.

Vì sao bootstrap theo trận: các possession trong cùng một trận không độc lập (cùng hai đội, cùng thế trận), nên lấy mẫu
lại từng possession sẽ cho khoảng tin cậy hẹp giả tạo. Ở đây đơn vị lấy mẫu lại là cả trận.

``auc_roc`` và ``average_precision`` viết lại bằng numpy (cùng định nghĩa với scikit-learn, kiểm trong tests) để vòng
bootstrap chạy nhanh.
"""
from __future__ import annotations

import numpy as np
from scipy.stats import rankdata

__all__ = ["auc_roc", "average_precision", "brier", "log_loss", "calibration_bins", "expected_calibration_error",
           "confusion", "threshold_metrics", "roc_points", "pr_points", "cluster_bootstrap"]


def _arr(y, s) -> tuple[np.ndarray, np.ndarray]:
    y, s = np.asarray(y, dtype=float).ravel(), np.asarray(s, dtype=float).ravel()
    if y.shape != s.shape:
        raise ValueError("y và điểm phải cùng độ dài")
    return y, s


def auc_roc(y, s) -> float:
    """Diện tích dưới đường ROC = thống kê Mann-Whitney (điểm bằng nhau tính nửa). NaN nếu chỉ có một lớp."""
    y, s = _arr(y, s)
    n_pos = float(y.sum())
    n_neg = float(len(y) - n_pos)
    if n_pos == 0 or n_neg == 0:
        return float("nan")
    r = rankdata(s)
    return float((r[y == 1].sum() - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg))


def average_precision(y, s) -> float:
    """AUC-PR theo định nghĩa average precision: Σ (R_k − R_{k−1})·P_k trên các ngưỡng phân biệt."""
    y, s = _arr(y, s)
    n_pos = float(y.sum())
    if n_pos == 0:
        return float("nan")
    order = np.argsort(-s, kind="mergesort")
    ys, ss = y[order], s[order]
    last = np.r_[np.flatnonzero(np.diff(ss) != 0), len(ss) - 1]          # vị trí cuối của mỗi nhóm điểm bằng nhau
    tp = np.cumsum(ys)[last]
    precision = tp / (last + 1.0)
    recall = tp / n_pos
    return float(np.sum(np.diff(np.r_[0.0, recall]) * precision))


def brier(y, p) -> float:
    y, p = _arr(y, p)
    return float(np.mean((p - y) ** 2))


def log_loss(y, p, eps: float = 1e-7) -> float:
    y, p = _arr(y, p)
    p = np.clip(p, eps, 1 - eps)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def calibration_bins(y, p, n_bins: int = 10) -> list[dict]:
    """Chia [0, 1] thành ``n_bins`` khoảng đều; mỗi khoảng: số mẫu, xác suất dự đoán trung bình, tỉ lệ dương thực tế."""
    y, p = _arr(y, p)
    idx = np.minimum((p * n_bins).astype(int), n_bins - 1)
    out = []
    for b in range(n_bins):
        m = idx == b
        n = int(m.sum())
        out.append({"lo": b / n_bins, "hi": (b + 1) / n_bins, "n": n,
                    "mean_pred": float(p[m].mean()) if n else float("nan"),
                    "frac_pos": float(y[m].mean()) if n else float("nan")})
    return out


def expected_calibration_error(y, p, n_bins: int = 10) -> float:
    """ECE = Σ_b (n_b / n)·|tỉ lệ dương thực tế − xác suất dự đoán trung bình|."""
    bins = calibration_bins(y, p, n_bins)
    n = sum(b["n"] for b in bins)
    return float(sum(b["n"] / n * abs(b["frac_pos"] - b["mean_pred"]) for b in bins if b["n"]))


def confusion(y, s, threshold: float) -> dict[str, int]:
    """Dự đoán dương khi điểm ≥ ngưỡng (cùng quy ước với ``train_utils.classification_metrics``)."""
    y, s = _arr(y, s)
    pred = s >= threshold
    pos = y == 1
    return {"tp": int((pred & pos).sum()), "fp": int((pred & ~pos).sum()),
            "tn": int((~pred & ~pos).sum()), "fn": int((~pred & pos).sum())}


def threshold_metrics(y, s, threshold: float) -> dict[str, float]:
    c = confusion(y, s, threshold)
    tp, fp, tn, fn = c["tp"], c["fp"], c["tn"], c["fn"]
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    spec = tn / (tn + fp) if tn + fp else 0.0
    return {**c, "precision": prec, "recall": rec, "specificity": spec,
            "f1": 2 * prec * rec / (prec + rec) if prec + rec else 0.0,
            "accuracy": (tp + tn) / max(tp + fp + tn + fn, 1), "balanced_accuracy": (rec + spec) / 2}


def _thin(*cols: np.ndarray, max_points: int) -> list[np.ndarray]:
    """Giữ tối đa ``max_points`` điểm cách đều theo chỉ số, luôn giữ điểm đầu và điểm cuối."""
    n = len(cols[0])
    if n <= max_points:
        return list(cols)
    keep = np.unique(np.round(np.linspace(0, n - 1, max_points)).astype(int))
    return [c[keep] for c in cols]


def roc_points(y, s, max_points: int = 240) -> dict[str, list[float]]:
    """Các điểm (FPR, TPR) theo ngưỡng giảm dần, bắt đầu ở (0, 0) và kết thúc ở (1, 1)."""
    y, s = _arr(y, s)
    order = np.argsort(-s, kind="mergesort")
    ys, ss = y[order], s[order]
    last = np.r_[np.flatnonzero(np.diff(ss) != 0), len(ss) - 1]
    tp, fp = np.cumsum(ys)[last], np.cumsum(1 - ys)[last]
    tpr = np.r_[0.0, tp / max(tp[-1], 1.0)]
    fpr = np.r_[0.0, fp / max(fp[-1], 1.0)]
    thr = np.r_[np.inf, ss[last]]
    fpr, tpr, thr = _thin(fpr, tpr, thr, max_points=max_points)
    return {"fpr": fpr.tolist(), "tpr": tpr.tolist(), "threshold": [None if not np.isfinite(t) else float(t) for t in thr]}


def pr_points(y, s, max_points: int = 240) -> dict[str, list[float]]:
    """Các điểm (recall, precision) theo ngưỡng giảm dần."""
    y, s = _arr(y, s)
    order = np.argsort(-s, kind="mergesort")
    ys, ss = y[order], s[order]
    last = np.r_[np.flatnonzero(np.diff(ss) != 0), len(ss) - 1]
    tp = np.cumsum(ys)[last]
    precision, recall, thr = tp / (last + 1.0), tp / max(float(ys.sum()), 1.0), ss[last]
    recall, precision, thr = _thin(recall, precision, thr, max_points=max_points)
    return {"recall": recall.tolist(), "precision": precision.tolist(), "threshold": thr.tolist()}


def cluster_bootstrap(groups, stat_fn, n_boot: int = 1000, seed: int = 42) -> np.ndarray:
    """Bootstrap theo cụm. ``groups`` [n]: nhãn cụm (trận) của từng mẫu; ``stat_fn(idx)`` nhận mảng chỉ số mẫu (có lặp)
    và trả một số hoặc một vector. Trả mảng [n_boot, k]; lần lấy mẫu cho NaN vẫn được giữ (người gọi tự bỏ)."""
    groups = np.asarray(groups)
    uniq, inv = np.unique(groups, return_inverse=True)
    members = [np.flatnonzero(inv == k) for k in range(len(uniq))]
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n_boot):
        pick = rng.integers(0, len(uniq), len(uniq))
        idx = np.concatenate([members[k] for k in pick])
        out.append(np.atleast_1d(np.asarray(stat_fn(idx), dtype=float)))
    return np.vstack(out)
