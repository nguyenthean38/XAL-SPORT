"""Kiểm thử bộ giải thích: mask theo lô tách đúng theo đồ thị, w_e tổng = 1, ánh xạ về player_id."""
import torch
import pytest
from torch_geometric.data import Data

from xai_football.explain.gnn_explainer import build_explainer, edges_to_rows, explain_batch, explain_graph, rows_to_frame
from xai_football.models.gnn import GraphClassifier


def _graph(seed, n_edges):
    g = torch.Generator().manual_seed(seed)
    src = torch.randint(0, 4, (n_edges,), generator=g); dst = torch.randint(0, 4, (n_edges,), generator=g)
    d = Data(x=torch.randn(4, 16, generator=g), edge_index=torch.stack([src, dst]),
             edge_attr=torch.randn(n_edges, 7, generator=g), y=torch.tensor([1.0]), u=torch.randn(1, 13, generator=g))
    d.player_ids = torch.tensor([100 + seed * 10 + i for i in range(4)])
    d.match_id, d.possession, d.team, d.split = 1, seed, "A", "test"
    return d


def test_explain_batch_splits_masks_per_graph():
    model = GraphClassifier("gat", 16, 7, 13, hidden=32, layers=2, heads=4).eval()
    graphs = [_graph(1, 3), _graph(2, 5), _graph(3, 2)]
    ex = build_explainer(model, epochs=5, lr=0.05, edge_size=0.05)
    masks, y_hats = explain_batch(ex, graphs, batch_size=2)
    assert [m.numel() for m in masks] == [3, 5, 2]
    assert len(y_hats) == 3 and all(0 <= y <= 1 for y in y_hats)
    m_single, y_single = explain_graph(ex, graphs[1])
    assert m_single.numel() == 5 and 0 <= y_single <= 1


def test_edges_to_rows_maps_player_ids_and_normalises():
    g = _graph(4, 4)
    rows = edges_to_rows(g, torch.tensor([0.1, 0.4, 0.3, 0.2]), 0.7)
    df = rows_to_frame(rows)
    assert len(df) == 4 and df["w_e"].sum() == pytest.approx(1.0)
    pids = set(g.player_ids.tolist())
    assert set(df.src_player_id) <= pids and set(df.dst_player_id) <= pids
    assert (df.y_hat == 0.7).all() and (df.y == 1.0).all() and (df.possession == 4).all()
    # cạnh k nối player_ids[src_k] -> player_ids[dst_k]
    src, dst = g.edge_index.tolist()
    assert df.src_player_id.iloc[0] == g.player_ids[src[0]].item() and df.dst_player_id.iloc[0] == g.player_ids[dst[0]].item()
