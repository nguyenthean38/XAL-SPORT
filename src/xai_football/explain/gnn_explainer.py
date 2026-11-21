"""Giải thích mô hình GNN ở mức cạnh bằng GNNExplainer (Ying et al., 2019) qua torch_geometric.explain.

Mỗi possession (đồ thị) → mask cạnh ``w_e`` chuẩn hoá tổng = 1 (đúng định nghĩa trong công thức
Hybrid Centrality) cùng xác suất dự đoán ``ŷ_s``.  Cạnh (i → j) được ánh xạ về
(``src_player_id``, ``dst_player_id``) nhờ ``Data.player_ids``.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import torch
from torch_geometric.data import Data
from torch_geometric.explain import Explainer, GNNExplainer

from .metrics import normalise_mask

EDGE_COLUMNS = ["match_id", "possession", "team", "split", "src_player_id", "dst_player_id", "w_e", "y", "y_hat"]


def build_explainer(model, epochs: int = 100, lr: float = 0.01, node_mask: bool = False,
                    edge_size: float | None = None, edge_ent: float | None = None) -> Explainer:
    """GNNExplainer cho phân loại đồ thị nhị phân, mask ở mức cạnh (object).

    ``edge_size`` (mặc định PyG 0.005) phạt tổng khối lượng mask → mask thưa hơn khi tăng;
    ``edge_ent`` (mặc định 1.0) phạt entropy → đẩy mask về 0/1.
    """
    coeffs = {}
    if edge_size is not None:
        coeffs["edge_size"] = edge_size
    if edge_ent is not None:
        coeffs["edge_ent"] = edge_ent
    return Explainer(
        model=model,
        algorithm=GNNExplainer(epochs=epochs, lr=lr, **coeffs),
        explanation_type="model",
        edge_mask_type="object",
        node_mask_type="attributes" if node_mask else None,
        model_config=dict(mode="binary_classification", task_level="graph", return_type="raw"),
    )


def explain_graph(explainer: Explainer, g: Data) -> tuple[torch.Tensor, float]:
    """Trả về (edge_mask thô [E], ŷ). ``g`` đã chuẩn hoá."""
    expl = explainer(g.x, g.edge_index, edge_attr=g.edge_attr, u=g.u)
    y_hat = float(torch.sigmoid(expl.prediction.view(-1)[0]).item())
    return expl.edge_mask.detach(), y_hat


def explain_batch(explainer: Explainer, graphs: list[Data], batch_size: int = 64,
                  seed: int = 42) -> tuple[list[torch.Tensor], list[float]]:
    """Giải thích nhiều đồ thị cùng lúc (nhanh hơn ~30 lần so với từng đồ thị).

    Các đồ thị trong một lô là các thành phần rời rạc nên mask của chúng độc lập về mặt gradient,
    NHƯNG hàm mục tiêu của GNNExplainer (PyG) không đồng nhất theo quy mô lô: loss dự đoán lấy
    **trung bình** theo đồ thị, phạt entropy lấy trung bình theo cạnh, còn phạt kích thước
    ``edge_size · Σ sigmoid(mask)`` lấy **tổng** trên mọi cạnh của lô. Với lô B đồ thị, phạt kích
    thước vì vậy mạnh gấp B lần so với giải thích đơn lẻ và làm mask co về đều (lỗi được phát hiện
    khi rà soát 17/10/2026). Hàm này sửa bằng cách đặt ``edge_size_eff = edge_size / B`` cho từng
    lô (B = số đồ thị thực tế của lô, kể cả lô cuối ngắn hơn) để tương đương với giải thích đơn lẻ.
    """
    from torch_geometric.loader import DataLoader

    coeffs = explainer.algorithm.coeffs
    base_edge_size = float(coeffs["edge_size"])
    masks: list[torch.Tensor] = []
    y_hats: list[float] = []
    try:
        for k, b in enumerate(DataLoader(graphs, batch_size=batch_size, shuffle=False)):
            coeffs["edge_size"] = base_edge_size / int(b.num_graphs)
            torch.manual_seed(seed + k)
            expl = explainer(b.x, b.edge_index, edge_attr=b.edge_attr, u=b.u, batch=b.batch)
            sizes = torch.bincount(b.batch[b.edge_index[0]], minlength=b.num_graphs).tolist()
            masks.extend(m.detach().clone() for m in torch.split(expl.edge_mask.detach(), sizes))
            y_hats.extend(torch.sigmoid(expl.prediction.view(-1)).tolist())
    finally:
        coeffs["edge_size"] = base_edge_size
    return masks, y_hats


def edges_to_rows(g_raw: Data, edge_mask: torch.Tensor, y_hat: float) -> list[dict]:
    """Chuyển mask cạnh thành các dòng (cầu thủ chuyền, cầu thủ nhận, w_e) cho bảng edge_importance."""
    w = normalise_mask(edge_mask).numpy()
    pids = g_raw.player_ids.numpy()
    src, dst = g_raw.edge_index.numpy()
    y = float(g_raw.y.view(-1)[0].item())
    return [dict(match_id=int(g_raw.match_id), possession=int(g_raw.possession), team=str(g_raw.team),
                 split=str(getattr(g_raw, "split", "")), src_player_id=int(pids[s]), dst_player_id=int(pids[d]),
                 w_e=float(w[k]), y=y, y_hat=y_hat) for k, (s, d) in enumerate(zip(src, dst))]


def rows_to_frame(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=EDGE_COLUMNS)
    for c in ("match_id", "possession", "src_player_id", "dst_player_id"):
        df[c] = df[c].astype("int64")
    return df


# --------------------------------------------------------------------------- #
# Hình minh hoạ
# --------------------------------------------------------------------------- #
def plot_explanation(g_raw: Data, edge_mask: torch.Tensor, y_hat: float, node_xy: np.ndarray,
                     names: dict[int, str], title: str, path: Path, top_frac: float = 0.3) -> None:
    """Vẽ possession trên sân: đỉnh tại ``node_xy`` ([n, 2] đơn vị StatsBomb 120×80), độ dày/màu cạnh = w_e."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    w = normalise_mask(edge_mask).numpy()
    src, dst = g_raw.edge_index.numpy()
    pids = g_raw.player_ids.numpy()
    k = max(1, int(np.ceil(top_frac * len(w))))
    top = set(np.argsort(-w)[:k].tolist())

    fig, ax = plt.subplots(figsize=(9, 6.2))
    ax.plot([0, 120, 120, 0, 0], [0, 0, 80, 80, 0], color="black", lw=1)
    ax.plot([60, 60], [0, 80], color="black", lw=1)
    ax.add_patch(plt.Circle((60, 40), 10, fill=False, color="black", lw=1))
    for x0, s in ((0, 1), (120, -1)):
        ax.plot([x0, x0 + s * 18, x0 + s * 18, x0], [18, 18, 62, 62], color="black", lw=1)
        ax.plot([x0, x0 + s * 6, x0 + s * 6, x0], [30, 30, 50, 50], color="black", lw=1)
    wmax = max(w.max(), 1e-9)
    for e, (s, d) in enumerate(zip(src, dst)):
        if s == d:
            continue
        (x1, y1), (x2, y2) = node_xy[s], node_xy[d]
        col = "tab:red" if e in top else "tab:blue"
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="-|>", color=col, alpha=0.35 + 0.65 * w[e] / wmax,
                                    lw=0.8 + 6 * w[e] / wmax, shrinkA=9, shrinkB=9))
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 1.5, f"{w[e]:.2f}", fontsize=7, color=col, ha="center")
    for i, (x, y) in enumerate(node_xy):
        ax.scatter(x, y, s=320, color="white", edgecolor="black", zorder=3)
        ax.text(x, y - 4.5, names.get(int(pids[i]), str(pids[i])), ha="center", va="top", fontsize=8, zorder=4)
    ax.set_xlim(-3, 123); ax.set_ylim(-3, 83); ax.set_aspect("equal"); ax.axis("off")
    ax.set_title(f"{title}\nŷ = {y_hat:.2f}; số trên cạnh = w_e (tổng = 1); đỏ = top {int(top_frac*100)}% cạnh quan trọng nhất",
                 fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
