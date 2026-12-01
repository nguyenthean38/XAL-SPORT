"""Độ đo so sánh các phương pháp giải thích ở mức CẦU THỦ, tính từ bảng giá trị v(S) của một pha bóng.

Với một thứ tự cầu thủ (điểm giảm dần) gồm n người, gọi T_k là k người đứng đầu:
  đường deletion  d_k = v(N ∖ T_k),  k = 0…n  (bỏ dần người quan trọng nhất)
  đường insertion a_k = v(T_k),      k = 0…n  (thêm dần người quan trọng nhất vào đồ thị "rỗng")
* Deletion AUC / Insertion AUC (Petsiuk et al., 2018, mục 4.1): diện tích dưới hai đường, trục hoành là tỉ lệ cầu thủ đã bỏ (thêm).
  Deletion thấp là tốt, insertion cao là tốt.
* AOPC (Samek et al., 2017, phương trình 11): (1/(L+1)) Σ_{k=0}^{L} [f(x⁰) − f(x^k)] với L = n, bỏ hết cầu thủ. Cao là tốt.
* Fidelity+ = v(N) − v(N ∖ T), Fidelity− = v(N) − v(T) với T = 30% cầu thủ đứng đầu (Yuan et al., 2022); bản không dấu lấy trị
  tuyệt đối từng pha bóng (Amara et al., 2022, phụ lục A.4, "model focus").

Vì có đủ bảng v(S) (n ≤ 11) nên hai mốc được tính CHÍNH XÁC, không lấy mẫu: thứ tự ngẫu nhiên (kỳ vọng) và thứ tự tốt nhất có thể.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import torch
from torch_geometric.data import Batch, Data

from .shapley import coalition_masks


# --------------------------------------------------------------------------- #
# Đường cong và độ đo
# --------------------------------------------------------------------------- #
def removal_curves(v: np.ndarray, order: np.ndarray) -> dict[str, np.ndarray]:
    """Đường deletion và insertion [n + 1] theo ``order`` (chỉ số cầu thủ, quan trọng nhất trước)."""
    n = len(order)
    full = (1 << n) - 1
    codes = np.zeros(n + 1, dtype=np.int64)
    for k, i in enumerate(order):
        codes[k + 1] = codes[k] | (1 << int(i))
    return {"deletion": v[full & ~codes], "insertion": v[codes]}


def auc(curve: np.ndarray) -> float:
    """Diện tích dưới đường cong (hình thang), trục hoành chuẩn hoá về [0, 1]."""
    return float(np.trapezoid(curve, dx=1.0 / (len(curve) - 1)))


def aopc(deletion: np.ndarray) -> float:
    return float(np.mean(deletion[0] - deletion))


@lru_cache(maxsize=None)
def _layers(n: int):
    """Theo từng kích thước s ≥ 1: (mã các nhóm, mã nhóm con khi bớt đúng một người [m, s])."""
    member = coalition_masks(n)
    size = member.sum(1)
    out = []
    for s in range(1, n + 1):
        codes = np.flatnonzero(size == s)
        pred = np.stack([c & ~(1 << np.flatnonzero(member[c])) for c in codes])
        out.append((codes, pred))
    return size, out


def curve_bounds(v: np.ndarray) -> dict[str, dict[str, float]]:
    """Mốc ``random`` (kỳ vọng trên mọi thứ tự) và ``best`` (tối ưu riêng từng độ đo, quy hoạch động trên các nhóm con)."""
    n = int(round(np.log2(len(v))))
    size, layers = _layers(n)
    mean_size = np.array([v[size == s].mean() for s in range(n + 1)])
    dele, ins = mean_size[::-1], mean_size
    lo, hi = v.copy(), v.copy()                       # tổng nhỏ nhất / lớn nhất của một chuỗi ∅ ⊂ … ⊂ S
    for codes, pred in layers:
        lo[codes] = v[codes] + lo[pred].min(1)
        hi[codes] = v[codes] + hi[pred].max(1)
    ends = 0.5 * (v[0] + v[-1])
    rnd = {"deletion_auc": auc(dele), "insertion_auc": auc(ins), "aopc": aopc(dele)}
    best = {"deletion_auc": float((lo[-1] - ends) / n), "insertion_auc": float((hi[-1] - ends) / n),
            "aopc": float(v[-1] - lo[-1] / (n + 1))}
    for k in (1, 2):
        if n >= k + 2:
            rnd[f"drop{k}"] = float(v[-1] - mean_size[n - k])
            best[f"drop{k}"] = float(v[-1] - v[size == n - k].min())
    return {"random": rnd, "best": best}


def topk_players(score: np.ndarray, frac: float) -> np.ndarray:
    """Chỉ số ⌈frac·n⌉ cầu thủ điểm cao nhất (ít nhất một người)."""
    k = max(1, int(np.ceil(frac * len(score) - 1e-9)))
    return np.argsort(-np.asarray(score, dtype=float), kind="stable")[:k]


def fidelity_players(v: np.ndarray, top: np.ndarray, top_abs: np.ndarray) -> dict[str, float]:
    full = len(v) - 1
    code = lambda t: int(sum(1 << int(i) for i in t))
    a, b = code(top), code(top_abs)
    return {"fid_plus": float(v[full] - v[full & ~a]), "fid_minus": float(v[full] - v[a]),
            "fid_plus_abs": float(abs(v[full] - v[full & ~b])), "fid_minus_abs": float(abs(v[full] - v[b]))}


# --------------------------------------------------------------------------- #
# Hai phương pháp giải thích bổ sung cho mức cầu thủ
# --------------------------------------------------------------------------- #
def integrated_gradients(model, g: Data, steps: int = 64) -> tuple[np.ndarray, float]:
    """Integrated Gradients (Sundararajan et al., 2017, phương trình 1) của xác suất ŷ, đồ thị ĐÃ chuẩn hoá.

    Mốc x′: mọi đặc trưng đỉnh và cạnh = 0 sau z-score (= trung bình tập train), u giữ nguyên, tức đúng v(∅) của hàm giá trị
    "mean". Điểm cầu thủ = tổng theo đặc trưng của đỉnh + nửa phần của mỗi cạnh gắn với cầu thủ (cạnh tự thân: cả phần).
    Trả (điểm [n], sai lệch cộng đủ Σ − (F(x) − F(x′)))."""
    n, E = g.x.size(0), g.edge_index.size(1)
    alpha = (torch.arange(steps, dtype=g.x.dtype) + 0.5) / steps            # quy tắc điểm giữa
    x = (alpha.view(-1, 1, 1) * g.x.unsqueeze(0)).reshape(steps * n, -1).requires_grad_(True)
    ea = (alpha.view(-1, 1, 1) * g.edge_attr.unsqueeze(0)).reshape(steps * E, -1).requires_grad_(True)
    off = (torch.arange(steps) * n).view(-1, 1)
    ei = torch.stack([(g.edge_index[0].view(1, E) + off).reshape(-1), (g.edge_index[1].view(1, E) + off).reshape(-1)])
    batch = torch.arange(steps).repeat_interleave(n)
    u = g.u.view(1, -1)
    with torch.enable_grad():
        p = torch.sigmoid(model(x, ei, ea, batch, u.expand(steps, -1)))
        gx, ge = torch.autograd.grad(p.sum(), [x, ea])
    node = (gx.view(steps, n, -1).mean(0) * g.x).sum(1).double().numpy()
    edge = (ge.view(steps, E, -1).mean(0) * g.edge_attr).sum(1).double().numpy()
    out = node.copy()
    src, dst = g.edge_index.numpy()
    np.add.at(out, src, 0.5 * edge)
    np.add.at(out, dst, 0.5 * edge)
    with torch.no_grad():
        full = float(torch.sigmoid(model(g.x, g.edge_index, g.edge_attr, None, u)))
        zero = float(torch.sigmoid(model(torch.zeros_like(g.x), g.edge_index, torch.zeros_like(g.edge_attr), None, u)))
    return out, float(out.sum() - (full - zero))


def node_mask_batch(model, graphs: list[Data], epochs: int, lr: float, edge_size: float | None = None, node_size: float = 1.0,
                    seed: int = 42, batch_size: int = 64, log=None) -> list[np.ndarray]:
    """GNNExplainer (PyG) với mặt nạ ĐỈNH (``node_mask_type="object"``), không có mặt nạ cạnh. Trả điểm [n] cho từng đồ thị.

    Số hạng phạt kích thước của mặt nạ đỉnh trong PyG lấy TRUNG BÌNH theo đỉnh, cùng quy mô với số hạng dự đoán (trung bình
    theo đồ thị), nên chạy theo lô không gặp lỗi tỉ lệ như mặt nạ cạnh. ``edge_size`` không dùng (giữ để gọi chung tham số)."""
    from torch_geometric.explain import Explainer, GNNExplainer

    ex = Explainer(model=model, algorithm=GNNExplainer(epochs=epochs, lr=lr, node_feat_size=node_size), explanation_type="model",
                   node_mask_type="object", edge_mask_type=None,
                   model_config=dict(mode="binary_classification", task_level="graph", return_type="raw"))
    out: list[np.ndarray] = []
    for a in range(0, len(graphs), batch_size):
        part = graphs[a:a + batch_size]
        b = Batch.from_data_list([Data(x=g.x, edge_index=g.edge_index, edge_attr=g.edge_attr, u=g.u) for g in part])
        torch.manual_seed(seed + a // batch_size)
        with torch.enable_grad():
            e = ex(b.x, b.edge_index, edge_attr=b.edge_attr, u=b.u, batch=b.batch)
        m = e.node_mask.detach().view(b.num_nodes, -1)[:, 0].double().numpy()
        out.extend(np.split(m, np.cumsum([g.x.size(0) for g in part])[:-1]))
        if log is not None and (a // batch_size) % 30 == 29:
            log(a + len(part))
    return out
