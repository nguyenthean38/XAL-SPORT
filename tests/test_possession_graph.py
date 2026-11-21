"""Kiểm thử đồ thị possession (bước 5) trên dữ liệu thật trong data/processed.

Bỏ qua (skip) toàn bộ nếu chưa có events.parquet / possessions.parquet.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

torch = pytest.importorskip("torch")
pytest.importorskip("torch_geometric")

from xai_football.data.possessions import iter_possessions  # noqa: E402
from xai_football.graphs.possession_graph import (  # noqa: E402
    EDGE_FEATURES, GRAPH_FEATURES, NODE_FEATURES, build_graph_dataset, iter_possessions_fast,
    possession_to_graph)

PROC = ROOT / "data" / "processed"
N_SAMPLE = 400  # số possession lấy mẫu để kiểm thử nhanh


@pytest.fixture(scope="module")
def data():
    ev_path, poss_path = PROC / "events.parquet", PROC / "possessions.parquet"
    if not ev_path.exists() or not poss_path.exists():
        pytest.skip("Chưa có data/processed (chạy scripts/02_preprocess.py trước)")
    events = pd.read_parquet(ev_path)
    poss = pd.read_parquet(poss_path)
    # lấy mẫu: toàn bộ possession dương (có cú sút) + một phần possession âm
    pos = poss[poss["y"] == 1].sample(min(N_SAMPLE // 2, int((poss["y"] == 1).sum())), random_state=0)
    neg = poss[poss["y"] == 0].sample(min(N_SAMPLE // 2, int((poss["y"] == 0).sum())), random_state=0)
    sample = pd.concat([pos, neg]).sort_values(["match_id", "possession"]).reset_index(drop=True)
    return events, sample


@pytest.fixture(scope="module")
def pairs(data):
    """Danh sách (row, g, Data) cho mẫu possession."""
    events, sample = data
    out = []
    for row, g in iter_possessions_fast(events, sample):
        out.append((row, g, possession_to_graph(row, g)))
    assert len(out) == len(sample)
    return out


def test_no_events_after_first_shot(pairs):
    """Sự kiện dùng dựng đồ thị phải có index < first_shot_index (không rò rỉ nhãn)."""
    n_checked = 0
    for row, g, _ in pairs:
        fsi = row.first_shot_index
        if fsi is None or (isinstance(fsi, float) and np.isnan(fsi)):
            assert row.y == 0
            continue
        assert (g["index"] < fsi).all(), (row.match_id, row.possession)
        assert not (g["type"] == "Shot").any(), (row.match_id, row.possession)
        n_checked += 1
    assert n_checked > 0


def test_fast_iterator_matches_reference(data):
    """iter_possessions_fast cho cùng tập sự kiện với data.possessions.iter_possessions."""
    events, sample = data
    ref = {(r.match_id, r.possession): g["index"].tolist() for r, g in iter_possessions(events, sample)}
    fast = {(r.match_id, r.possession): g["index"].tolist() for r, g in iter_possessions_fast(events, sample)}
    assert ref == fast


def test_player_ids_match_x(pairs):
    for row, g, d in pairs:
        if d is None:
            continue
        assert d.player_ids.dtype == torch.long
        assert d.player_ids.shape[0] == d.x.shape[0] == d.num_nodes
        assert len(set(d.player_ids.tolist())) == d.num_nodes, "player_ids trùng lặp"
        # mọi cầu thủ trong đồ thị phải xuất hiện trong sự kiện (người chuyền/chạm bóng hoặc người nhận)
        seen = set(g["player_id"].dropna().astype(int)) | set(g["pass_recipient_id"].dropna().astype(int))
        assert set(d.player_ids.tolist()) <= seen
        # edge_index trỏ vào đỉnh hợp lệ
        assert d.edge_index.shape[0] == 2 and int(d.edge_index.max()) < d.num_nodes
        # cạnh không lặp (đã gộp)
        pairs_e = set(map(tuple, d.edge_index.t().tolist()))
        assert len(pairs_e) == d.edge_index.shape[1]


def test_shapes_and_no_nan(pairs):
    for _, _, d in pairs:
        if d is None:
            continue
        assert d.x.shape[1] == len(NODE_FEATURES)
        assert d.edge_attr.shape == (d.edge_index.shape[1], len(EDGE_FEATURES))
        assert d.u.shape == (1, len(GRAPH_FEATURES))
        assert d.y.shape == (1,) and d.y.dtype == torch.float32
        assert torch.isfinite(d.x).all()
        assert torch.isfinite(d.edge_attr).all()
        assert torch.isfinite(d.u).all()
        assert (d.edge_attr[:, 0] > 0).all(), "count (edge_weight cho GCN) phải dương"
        assert isinstance(d.match_id, int) and isinstance(d.possession, int) and isinstance(d.team, str)


def test_labels(pairs):
    n_pos = 0
    for row, _, d in pairs:
        if d is None:
            continue
        assert float(d.y.item()) == float(row.y)
        assert d.match_id == int(row.match_id) and d.possession == int(row.possession)
        assert d.team == str(row.team)
        n_pos += int(d.y.item() == 1.0)
    assert n_pos > 0


def test_edge_counts_match_passes(pairs):
    """Tổng count*n_pass = số đường chuyền có người nhận; cạnh = cặp (passer, recipient) duy nhất."""
    for row, g, d in pairs:
        if d is None:
            continue
        g = g[g["player_id"].notna()]
        p = g[(g["type"] == "Pass") & g["pass_recipient_id"].notna()]
        n_pass = len(p)
        assert n_pass > 0
        total = float(d.edge_attr[:, 0].sum().item())
        assert abs(total - 1.0) < 1e-4
        n_unique = len(set(zip(p["player_id"].astype(int), p["pass_recipient_id"].astype(int))))
        assert d.edge_index.shape[1] == n_unique


def test_build_graph_dataset_sets_split(data):
    events, sample = data
    graphs, skipped = build_graph_dataset(events, sample.head(50), return_skipped=True)
    assert len(graphs) + skipped == 50
    for d in graphs:
        assert d.split in ("train", "val", "test")


def test_skip_without_passes(data):
    """Possession không có đường chuyền hợp lệ → None."""
    events, sample = data
    row, g = next(iter(iter_possessions_fast(events, sample)))
    g_nopass = g[g["type"] != "Pass"]
    assert possession_to_graph(row, g_nopass) is None
    assert possession_to_graph(row, g.iloc[0:0]) is None
