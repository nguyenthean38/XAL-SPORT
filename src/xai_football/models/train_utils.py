"""Tiện ích huấn luyện / đánh giá cho bài toán phân loại nhị phân possession → sút.

Tách khỏi ``scripts/07_train_gnn.py`` để kiểm thử được (``tests/test_train_utils.py``) và để
các bước sau (08–10) dùng lại cùng một cách chọn ngưỡng / tính metric.

* ``best_f1_threshold(y_true, y_score)`` – ngưỡng tối đa F1 (chỉ dùng trên **val**).
* ``classification_metrics(y_true, y_score, threshold)`` – AUC-ROC, AUC-PR, F1, precision,
  recall, accuracy tại ngưỡng cho trước.
* ``train_epoch`` / ``evaluate`` – một epoch huấn luyện và dự đoán trên một danh sách đồ thị
  (đã chuẩn hoá), có tuỳ chọn ablation ``use_u`` / ``use_edge_attr``.
"""
from __future__ import annotations

from typing import Sequence

import numpy as np
import torch
from sklearn.metrics import (accuracy_score, average_precision_score, f1_score,
                             precision_recall_curve, precision_score, recall_score, roc_auc_score)
from torch_geometric.data import Data
from torch_geometric.loader import DataLoader

METRIC_NAMES = ("auc_roc", "auc_pr", "f1", "precision", "recall", "accuracy")


def best_f1_threshold(y_true: np.ndarray, y_score: np.ndarray) -> tuple[float, float]:
    """Ngưỡng ``t`` sao cho F1 của ``y_score >= t`` lớn nhất.

    Dùng ``precision_recall_curve`` (mỗi điểm ứng với một ngưỡng = một giá trị điểm số);
    điểm cuối cùng (recall = 0, không ngưỡng) bị bỏ qua. Trả về ``(threshold, f1_max)``.
    Nếu không có mẫu dương, trả về ``(0.5, 0.0)``.
    """
    y_true = np.asarray(y_true).astype(int)
    y_score = np.asarray(y_score, dtype=float)
    if y_true.sum() == 0:
        return 0.5, 0.0
    prec, rec, thr = precision_recall_curve(y_true, y_score)
    prec, rec = prec[:-1], rec[:-1]
    f1 = np.where(prec + rec > 0, 2 * prec * rec / np.maximum(prec + rec, 1e-12), 0.0)
    k = int(np.argmax(f1))
    return float(thr[k]), float(f1[k])


def classification_metrics(y_true: np.ndarray, y_score: np.ndarray, threshold: float = 0.5) -> dict[str, float]:
    """AUC-ROC, AUC-PR (average precision) và F1/precision/recall/accuracy tại ``threshold``.

    Dự đoán dương khi ``y_score >= threshold``. Khi ``y_true`` chỉ có một lớp, AUC = NaN.
    """
    y_true = np.asarray(y_true).astype(int)
    y_score = np.asarray(y_score, dtype=float)
    y_pred = (y_score >= threshold).astype(int)
    one_class = len(np.unique(y_true)) < 2
    return {
        "auc_roc": float("nan") if one_class else float(roc_auc_score(y_true, y_score)),
        "auc_pr": float("nan") if one_class else float(average_precision_score(y_true, y_score)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "accuracy": float(accuracy_score(y_true, y_pred)),
    }


def _inputs(b, use_u: bool, use_edge_attr: bool):
    """Chuẩn bị đầu vào theo biến thể ablation (u=None / edge_attr = 0)."""
    ea = b.edge_attr if use_edge_attr else torch.zeros_like(b.edge_attr)
    u = b.u if use_u else None
    return b.x, b.edge_index, ea, b.batch, u


def train_epoch(model, graphs: Sequence[Data], optimizer, loss_fn, batch_size: int,
                use_u: bool = True, use_edge_attr: bool = True) -> float:
    """Một epoch trên ``graphs`` (đã chuẩn hoá, xáo trộn); trả về loss trung bình theo đồ thị."""
    model.train()
    total, n = 0.0, 0
    for b in DataLoader(list(graphs), batch_size=batch_size, shuffle=True):
        optimizer.zero_grad()
        logits = model(*_inputs(b, use_u, use_edge_attr))
        loss = loss_fn(logits, b.y.view(-1))
        loss.backward()
        optimizer.step()
        total += float(loss) * b.num_graphs
        n += b.num_graphs
    return total / max(n, 1)


@torch.no_grad()
def evaluate(model, graphs: Sequence[Data], loss_fn=None, batch_size: int = 256,
             use_u: bool = True, use_edge_attr: bool = True) -> tuple[np.ndarray, np.ndarray, float]:
    """Dự đoán xác suất trên ``graphs`` (đã chuẩn hoá). Trả về ``(y_true, y_prob, loss)``."""
    model.eval()
    ys, ps, total, n = [], [], 0.0, 0
    # DataLoader không xáo trộn nên thứ tự dự đoán trùng thứ tự đầu vào
    for b in DataLoader(list(graphs), batch_size=batch_size, shuffle=False):
        logits = model(*_inputs(b, use_u, use_edge_attr))
        if loss_fn is not None:
            total += float(loss_fn(logits, b.y.view(-1))) * b.num_graphs
            n += b.num_graphs
        ys.append(b.y.view(-1).cpu())
        ps.append(torch.sigmoid(logits).cpu())
    y_true = torch.cat(ys).numpy() if ys else np.zeros(0)
    y_prob = torch.cat(ps).numpy() if ps else np.zeros(0)
    return y_true, y_prob, (total / n if n else float("nan"))
