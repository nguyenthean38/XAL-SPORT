"""Kiểm thử các độ đo so sánh phương pháp giải thích (explain/benchmark.py)."""
import sys
from itertools import permutations
from pathlib import Path

import numpy as np
import pytest
import torch
from torch_geometric.data import Data

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.explain.benchmark import (aopc, auc, curve_bounds, fidelity_players, integrated_gradients,  # noqa: E402
                                            node_mask_batch, removal_curves, topk_players)
from xai_football.explain.shapley import coalition_masks, shapley_from_values  # noqa: E402
from xai_football.models.gnn import GraphClassifier  # noqa: E402


def additive(w, c=0.1):
    return c + coalition_masks(len(w)) @ np.asarray(w, dtype=float)


def test_curves_of_additive_game():
    v = additive([0.4, 0.2, 0.1])
    c = removal_curves(v, np.array([0, 1, 2]))
    assert np.allclose(c["deletion"], [0.8, 0.4, 0.2, 0.1])
    assert np.allclose(c["insertion"], [0.1, 0.5, 0.7, 0.8])
    assert auc(c["deletion"]) == pytest.approx((0.4 + 0.4 + 0.2 + 0.05) / 3)
    assert aopc(c["deletion"]) == pytest.approx((0 + 0.4 + 0.6 + 0.7) / 4)


def test_bounds_match_brute_force():
    rng = np.random.default_rng(0)
    for n in (3, 4, 5):
        v = rng.random(1 << n)
        curves = [removal_curves(v, np.array(p)) for p in permutations(range(n))]
        d, i, a = ([auc(c["deletion"]) for c in curves], [auc(c["insertion"]) for c in curves], [aopc(c["deletion"]) for c in curves])
        b = curve_bounds(v)
        assert b["best"]["deletion_auc"] == pytest.approx(min(d))
        assert b["best"]["insertion_auc"] == pytest.approx(max(i))
        assert b["best"]["aopc"] == pytest.approx(max(a))
        assert b["random"]["deletion_auc"] == pytest.approx(np.mean(d))
        assert b["random"]["insertion_auc"] == pytest.approx(np.mean(i))
        assert b["random"]["aopc"] == pytest.approx(np.mean(a))


def test_shapley_order_is_optimal_for_additive_game():
    v = additive([0.05, 0.3, -0.1, 0.2])
    c = removal_curves(v, np.argsort(-shapley_from_values(v)))
    b = curve_bounds(v)["best"]
    assert auc(c["deletion"]) == pytest.approx(b["deletion_auc"])
    assert auc(c["insertion"]) == pytest.approx(b["insertion_auc"])


def test_predicted_class_flip_is_consistent():
    """Đổi lớp giải thích (v → 1 − v) thì φ đổi dấu và Fidelity không dấu giữ nguyên."""
    v = np.random.default_rng(1).random(16)
    assert np.allclose(shapley_from_values(1 - v), -shapley_from_values(v))
    t = np.array([1, 3])
    assert fidelity_players(v, t, t)["fid_plus_abs"] == pytest.approx(fidelity_players(1 - v, t, t)["fid_plus_abs"])


def test_topk_players_count():
    assert len(topk_players(np.arange(10), 0.3)) == 3
    assert len(topk_players(np.arange(3), 0.3)) == 1
    assert topk_players(np.array([0.1, 0.9, 0.5]), 0.3).tolist() == [1]


def _graph(n=5, seed=0):
    g = torch.Generator().manual_seed(seed)
    ei = torch.tensor([[0, 1, 2, 3, 1], [1, 2, 3, 4, 0]])
    return Data(x=torch.randn(n, 6, generator=g), edge_index=ei, edge_attr=torch.randn(5, 3, generator=g), u=torch.randn(1, 4, generator=g))


def test_integrated_gradients_completeness():
    torch.manual_seed(0)
    m = GraphClassifier("gat", 6, 3, 4, hidden=8, layers=2, heads=2, dropout=0.0).eval()
    a, gap = integrated_gradients(m, _graph(), steps=512)
    assert a.shape == (5,) and abs(gap) < 5e-3


def test_node_mask_batch_shapes_and_range():
    torch.manual_seed(0)
    m = GraphClassifier("gat", 6, 3, 4, hidden=8, layers=2, heads=2, dropout=0.0).eval()
    gs = [_graph(seed=s) for s in range(3)]
    out = node_mask_batch(m, gs, epochs=5, lr=0.05, batch_size=2)
    assert [len(o) for o in out] == [5, 5, 5]
    assert all((o >= 0).all() and (o <= 1).all() for o in out)
