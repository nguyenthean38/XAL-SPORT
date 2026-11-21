"""Mô hình GNN phân loại đồ thị possession → có dẫn đến cú sút hay không.

Hai kiến trúc (cfg["gnn"]["model"]):
* ``gcn`` – GCNConv thuần cấu trúc + đặc trưng đỉnh (không dùng đặc trưng cạnh) – baseline GNN.
* ``gat`` – GATv2Conv có ``edge_dim`` (dùng đặc trưng cạnh: số đường chuyền, tỉ lệ thành công, …).

Readout: ``global_mean_pool ‖ global_max_pool ‖ u`` → MLP → 1 logit.

Giao diện bắt buộc (để ``torch_geometric.explain.Explainer`` gọi được):
    ``model(x, edge_index, edge_attr=None, batch=None, u=None) -> logits [B]``
Chạy được với ``batch=None`` (một đồ thị) và ``u=None`` (thay bằng vector 0).

Chuẩn hoá đặc trưng: z-score theo thống kê tập train (``compute_norm`` / ``apply_norm``);
thống kê được lưu trong checkpoint để các bước giải thích / tổng quát hoá dùng lại.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, Sequence

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch_geometric.data import Data
from torch_geometric.loader import DataLoader
from torch_geometric.nn import GATv2Conv, GCNConv, global_max_pool, global_mean_pool

ARCHS = ("gcn", "gat")


class GraphClassifier(nn.Module):
    def __init__(self, arch: str, in_dim: int, edge_dim: int, u_dim: int, hidden: int = 64,
                 layers: int = 3, heads: int = 4, dropout: float = 0.2):
        super().__init__()
        if arch not in ARCHS:
            raise ValueError(f"arch phải thuộc {ARCHS}")
        self.arch, self.in_dim, self.edge_dim, self.u_dim = arch, in_dim, edge_dim, u_dim
        self.hidden, self.layers, self.heads, self.dropout = hidden, layers, heads, dropout

        self.convs = nn.ModuleList()
        self.norms = nn.ModuleList()
        d = in_dim
        for _ in range(layers):
            if arch == "gcn":
                self.convs.append(GCNConv(d, hidden, add_self_loops=True))
            else:
                assert hidden % heads == 0, "hidden phải chia hết cho heads"
                self.convs.append(GATv2Conv(d, hidden // heads, heads=heads, edge_dim=edge_dim,
                                            dropout=dropout, add_self_loops=True))
            self.norms.append(nn.BatchNorm1d(hidden))
            d = hidden
        self.head = nn.Sequential(
            nn.Linear(2 * hidden + u_dim, hidden), nn.ReLU(), nn.Dropout(dropout), nn.Linear(hidden, 1))

    def embed(self, x, edge_index, edge_attr=None, batch=None):
        """Nhúng đỉnh sau các tầng conv (dùng cho phân tích / vẽ)."""
        h = x
        for conv, bn in zip(self.convs, self.norms):
            if self.arch == "gat":
                h = conv(h, edge_index, edge_attr)
            else:
                h = conv(h, edge_index)
            h = F.relu(bn(h))
            h = F.dropout(h, p=self.dropout, training=self.training)
        return h

    def forward(self, x, edge_index, edge_attr=None, batch=None, u=None):
        if batch is None:
            batch = x.new_zeros(x.size(0), dtype=torch.long)
        h = self.embed(x, edge_index, edge_attr, batch)
        g = torch.cat([global_mean_pool(h, batch), global_max_pool(h, batch)], dim=1)
        n_graphs = g.size(0)
        if u is None:
            u = g.new_zeros(n_graphs, self.u_dim)
        elif u.dim() == 1:
            u = u.view(n_graphs, -1)
        return self.head(torch.cat([g, u], dim=1)).view(-1)

    def hparams(self) -> dict:
        return dict(arch=self.arch, in_dim=self.in_dim, edge_dim=self.edge_dim, u_dim=self.u_dim,
                    hidden=self.hidden, layers=self.layers, heads=self.heads, dropout=self.dropout)


# --------------------------------------------------------------------------- #
# Chuẩn hoá đặc trưng
# --------------------------------------------------------------------------- #
def compute_norm(graphs: Sequence[Data], eps: float = 1e-6) -> dict[str, torch.Tensor]:
    """Mean/std theo cột của x, edge_attr, u trên tập train."""
    x = torch.cat([g.x for g in graphs], 0)
    e = torch.cat([g.edge_attr for g in graphs if g.edge_attr is not None and g.edge_attr.numel() > 0], 0)
    u = torch.cat([g.u for g in graphs], 0)
    def ms(t):
        m, s = t.mean(0), t.std(0)
        s = torch.where(s < eps, torch.ones_like(s), s)
        return m, s
    xm, xs = ms(x); em, es = ms(e); um, us = ms(u)
    return {"x_mean": xm, "x_std": xs, "edge_mean": em, "edge_std": es, "u_mean": um, "u_std": us}


def apply_norm(g: Data, norm: dict[str, torch.Tensor]) -> Data:
    """Trả về bản sao đồ thị đã z-score (không đổi đồ thị gốc)."""
    h = g.clone()
    h.x = (g.x - norm["x_mean"]) / norm["x_std"]
    if g.edge_attr is not None and g.edge_attr.numel() > 0:
        h.edge_attr = (g.edge_attr - norm["edge_mean"]) / norm["edge_std"]
    h.u = (g.u - norm["u_mean"]) / norm["u_std"]
    return h


def normalise_all(graphs: Iterable[Data], norm: dict[str, torch.Tensor]) -> list[Data]:
    return [apply_norm(g, norm) for g in graphs]


# --------------------------------------------------------------------------- #
# Lưu / nạp / dự đoán
# --------------------------------------------------------------------------- #
def save_model(model: GraphClassifier, norm: dict, path: Path, threshold: float = 0.5, extra: dict | None = None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ckpt = {"state_dict": model.state_dict(), "arch": model.arch, "hparams": model.hparams(),
            "norm": {k: v.cpu() for k, v in norm.items()}, "threshold": float(threshold)}
    if extra:
        ckpt.update(extra)
    torch.save(ckpt, path)


def load_model(path: Path) -> tuple[GraphClassifier, dict, dict]:
    """Trả về (model ở chế độ eval, norm, hparams)."""
    ckpt = torch.load(Path(path), map_location="cpu", weights_only=False)
    hp = ckpt["hparams"]
    model = GraphClassifier(**hp)
    model.load_state_dict(ckpt["state_dict"])
    model.eval()
    hp = dict(hp, threshold=ckpt.get("threshold", 0.5))
    return model, ckpt["norm"], hp


@torch.no_grad()
def predict_graphs(model: GraphClassifier, graphs: Sequence[Data], norm: dict | None = None,
                   batch_size: int = 256) -> np.ndarray:
    """Xác suất ŷ cho từng đồ thị (theo thứ tự đầu vào). ``norm`` None nghĩa là đồ thị đã chuẩn hoá."""
    model.eval()
    gs = normalise_all(graphs, norm) if norm is not None else list(graphs)
    out = []
    for b in DataLoader(gs, batch_size=batch_size, shuffle=False):
        logits = model(b.x, b.edge_index, b.edge_attr, b.batch, b.u)
        out.append(torch.sigmoid(logits).cpu())
    return torch.cat(out).numpy() if out else np.zeros(0)


def feature_dims(graphs: Sequence[Data]) -> tuple[int, int, int]:
    g = graphs[0]
    return g.x.size(1), g.edge_attr.size(1), g.u.size(1)
