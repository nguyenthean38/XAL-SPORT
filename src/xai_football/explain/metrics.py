"""Độ đo chất lượng lời giải thích ở mức cạnh cho bài toán phân loại đồ thị.

* **Fidelity+** : |ŷ(G) − ŷ(G \\ top-k cạnh quan trọng)|  – xoá cạnh quan trọng thì dự đoán phải đổi nhiều.
* **Fidelity−** : |ŷ(G) − ŷ(chỉ giữ top-k cạnh)|          – chỉ giữ cạnh quan trọng thì dự đoán phải gần như cũ (nhỏ là tốt).
* **Sparsity**  : tỉ lệ khối lượng mask nằm trong top-k cạnh (gần 1 = giải thích tập trung).
* **Stability** : Spearman / cosine giữa mask gốc và mask khi thêm nhiễu Gaussian vào đặc trưng đỉnh.

Mọi hàm nhận đồ thị **đã chuẩn hoá** (sau ``apply_norm``) và mô hình ở chế độ eval.
"""
from __future__ import annotations

import numpy as np
import torch
from scipy.stats import spearmanr
from torch_geometric.data import Data


@torch.no_grad()
def predict_prob(model, g: Data, edge_keep: torch.Tensor | None = None) -> float:
    """ŷ của một đồ thị; ``edge_keep`` (bool [E]) giới hạn các cạnh được dùng."""
    ei, ea = g.edge_index, g.edge_attr
    if edge_keep is not None:
        ei = ei[:, edge_keep]
        ea = ea[edge_keep] if ea is not None else None
    logit = model(g.x, ei, ea, None, g.u)
    return float(torch.sigmoid(logit).item())


def topk_mask(edge_mask: torch.Tensor, topk: float) -> torch.Tensor:
    """Bool [E]: True cho ⌈topk·E⌉ cạnh có trọng số lớn nhất (ít nhất 1 cạnh)."""
    e = edge_mask.numel()
    k = max(1, int(np.ceil(topk * e)))
    idx = torch.topk(edge_mask, k).indices
    keep = torch.zeros(e, dtype=torch.bool)
    keep[idx] = True
    return keep


def normalise_mask(edge_mask: torch.Tensor) -> torch.Tensor:
    """Chuẩn hoá tổng = 1 (đúng định nghĩa w_e của Hybrid Centrality); mask toàn 0 → đều nhau."""
    m = edge_mask.detach().float().clamp(min=0)
    s = m.sum()
    return m / s if s > 0 else torch.full_like(m, 1.0 / max(m.numel(), 1))


def fidelity(model, g: Data, edge_mask: torch.Tensor, topk: float = 0.3) -> dict[str, float]:
    """Fidelity+ / Fidelity− / sparsity cho một đồ thị."""
    p_full = predict_prob(model, g)
    keep = topk_mask(edge_mask, topk)
    p_without = predict_prob(model, g, ~keep)
    p_only = predict_prob(model, g, keep)
    w = normalise_mask(edge_mask)
    return {
        "y_hat": p_full,
        "fidelity_plus": abs(p_full - p_without),
        "fidelity_minus": abs(p_full - p_only),
        "sparsity": float(w[keep].sum().item()),
        "n_edges": int(edge_mask.numel()),
    }


def random_fidelity(model, g: Data, topk: float = 0.3, samples: int = 3, seed: int = 0) -> dict[str, float]:
    """Baseline: mask ngẫu nhiên – để chứng minh lời giải thích học được có ý nghĩa."""
    gen = torch.Generator().manual_seed(int(seed))
    fp, fm = [], []
    for _ in range(samples):
        rnd = torch.rand(g.edge_index.size(1), generator=gen)
        r = fidelity(model, g, rnd, topk)
        fp.append(r["fidelity_plus"]); fm.append(r["fidelity_minus"])
    return {"fidelity_plus_random": float(np.mean(fp)), "fidelity_minus_random": float(np.mean(fm))}


def mask_similarity(m1: torch.Tensor, m2: torch.Tensor) -> dict[str, float]:
    a, b = m1.detach().float().numpy(), m2.detach().float().numpy()
    if len(a) < 3 or np.std(a) == 0 or np.std(b) == 0:
        rho = float("nan")
    else:
        rho = float(spearmanr(a, b).correlation)
    cos = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))
    return {"spearman": rho, "cosine": cos}


def stability(explain_fn, g: Data, base_mask: torch.Tensor, noise: float = 0.05, samples: int = 3,
              seed: int = 0) -> dict[str, float]:
    """``explain_fn(g) -> edge_mask``. Thêm nhiễu N(0, noise²) vào x (đã z-score) rồi giải thích lại."""
    gen = torch.Generator().manual_seed(int(seed))
    rhos, coss = [], []
    for _ in range(samples):
        h = g.clone()
        h.x = g.x + noise * torch.randn(g.x.shape, generator=gen)
        m = explain_fn(h)
        sim = mask_similarity(base_mask, m)
        rhos.append(sim["spearman"]); coss.append(sim["cosine"])
    return {"stability_spearman": float(np.nanmean(rhos)), "stability_cosine": float(np.mean(coss))}
