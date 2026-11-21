"""Kiểm thử mô hình GNN: shape đầu ra, chạy với batch=None / u=None, lưu-nạp, chuẩn hoá."""
import torch
import pytest
from torch_geometric.data import Data
from torch_geometric.loader import DataLoader

from xai_football.models.gnn import (
    GraphClassifier, apply_norm, compute_norm, load_model, predict_graphs, save_model)


def _graph(n=5, f=16, fe=7, fu=13, seed=0):
    g = torch.Generator().manual_seed(seed)
    ei = torch.tensor([[0, 1, 2, 3, 1], [1, 2, 3, 4, 3]])
    return Data(x=torch.rand(n, f, generator=g), edge_index=ei, edge_attr=torch.rand(ei.size(1), fe, generator=g),
                y=torch.tensor([1.0]), u=torch.rand(1, fu, generator=g))


@pytest.mark.parametrize("arch", ["gcn", "gat"])
def test_forward_shapes(arch):
    m = GraphClassifier(arch, 16, 7, 13, hidden=32, layers=2, heads=4).eval()
    g = _graph()
    out = m(g.x, g.edge_index, g.edge_attr, None, g.u)          # một đồ thị, batch=None
    assert out.shape == (1,)
    out2 = m(g.x, g.edge_index, g.edge_attr)                     # không có u
    assert out2.shape == (1,) and torch.isfinite(out2).all()
    b = next(iter(DataLoader([_graph(seed=i) for i in range(4)], batch_size=4)))
    outb = m(b.x, b.edge_index, b.edge_attr, b.batch, b.u)
    assert outb.shape == (4,)


def test_norm_and_save_load(tmp_path):
    graphs = [_graph(seed=i) for i in range(8)]
    norm = compute_norm(graphs)
    xs = torch.cat([apply_norm(g, norm).x for g in graphs])
    assert torch.allclose(xs.mean(0), torch.zeros(16), atol=1e-5)
    assert torch.allclose(xs.std(0), torch.ones(16), atol=1e-4)
    m = GraphClassifier("gat", 16, 7, 13, hidden=32, layers=2, heads=4)
    p = tmp_path / "m.pt"
    save_model(m, norm, p, threshold=0.3)
    m2, norm2, hp = load_model(p)
    assert hp["arch"] == "gat" and hp["threshold"] == 0.3
    pred1 = predict_graphs(m.eval(), graphs, norm)
    pred2 = predict_graphs(m2, graphs, norm2)
    assert pred1.shape == (8,) and ((pred1 >= 0) & (pred1 <= 1)).all()
    assert abs(pred1 - pred2).max() < 1e-6
