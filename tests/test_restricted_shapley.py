"""Kiểm thử giá trị Shapley giới hạn theo mạng chuyền bóng (explain/restricted.py)."""
import sys
from pathlib import Path

import networkx as nx
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.explain.restricted import connected_masks, hn_value, restricted_shapley  # noqa: E402
from xai_football.explain.shapley import coalition_masks, shapley_from_values  # noqa: E402


def test_connected_masks_match_networkx():
    rng = np.random.default_rng(0)
    for n in (2, 3, 5, 6):
        for _ in range(5):
            e = np.array([(i, j) for i in range(n) for j in range(n) if rng.random() < 0.25] or [(0, 0)]).T
            G = nx.Graph(); G.add_nodes_from(range(n)); G.add_edges_from((i, j) for i, j in e.T if i != j)
            ok = connected_masks(n, e)
            member = coalition_masks(n)
            assert not ok[0]
            for c in range(1, 1 << n):
                assert ok[c] == nx.is_connected(G.subgraph(np.flatnonzero(member[c]).tolist()))


def test_equals_shapley_on_complete_graph():
    n = 5
    v = np.random.default_rng(1).random(1 << n)
    e = np.array([(i, j) for i in range(n) for j in range(n) if i < j]).T
    assert np.allclose(restricted_shapley(v, connected_masks(n, e)), shapley_from_values(v))


def test_additive_game_any_graph():
    w = np.array([0.3, -0.1, 0.2, 0.05])
    v = 0.1 + coalition_masks(4) @ w
    assert np.allclose(restricted_shapley(v, connected_masks(4, np.array([[0, 1], [1, 2]]))), w)


def test_path_graph_by_hand_and_efficiency_fails():
    """Đường 0–1–2. Với người 0: C ∪ {0} liên thông khi C = ∅, {1}, {1,2}; trọng số 1/3, 1/6, 1/3 chuẩn hoá thành 2/5, 1/5, 2/5."""
    v = np.array([0.0, 0.1, 0.2, 0.5, 0.15, 0.3, 0.6, 1.0])          # mã nhị phân: bit 0, 1, 2
    r = restricted_shapley(v, connected_masks(3, np.array([[0, 1], [1, 2]])))
    assert r[0] == pytest.approx(2 / 5 * (0.1 - 0.0) + 1 / 5 * (0.5 - 0.2) + 2 / 5 * (1.0 - 0.6))
    assert r[2] == pytest.approx(2 / 5 * 0.15 + 1 / 5 * (0.6 - 0.2) + 2 / 5 * (1.0 - 0.5))
    # người 1: mọi C đều hợp lệ (∅, {0}, {2}, {0,2}) → đúng bằng Shapley thường
    assert r[1] == pytest.approx(shapley_from_values(v)[1])
    assert abs(r.sum() - (v[-1] - v[0])) > 1e-3                       # tính cộng đủ không còn giữ


def test_hn_equals_shapley_on_complete_graph():
    """Hamiache: trên đồ thị đầy đủ, giá trị HN trùng giá trị Shapley (trò chơi có v(∅) = 0)."""
    for n in (2, 3, 4):
        v = np.random.default_rng(n).random(1 << n); v[0] = 0.0
        e = np.array([(i, j) for i in range(n) for j in range(n) if i < j]).T
        assert np.allclose(hn_value(v, e), shapley_from_values(v), atol=1e-8)


def test_hn_path_weights_match_gstarx_figure_1a():
    """Hình 1(a) của GStarX: đồ thị đường 1–2–3, trọng số HN của m(1, S) là 1/2 (∅), 1/4 ({2}), 0 ({3}), 1/4 ({2, 3})."""
    e = np.array([[0, 1], [1, 2]])
    W = np.array([hn_value(np.eye(8)[c], e)[0] for c in range(8)])       # hệ số của v(S) trong φ_1, S = mã c (bit 0 = người 1)
    # φ_1 = 1/2 v1 + 1/4 (v12 − v2) + 0 (v13 − v3) + 1/4 (v123 − v23)
    assert np.allclose(W, [0, 0.5, -0.25, 0.25, 0, 0, -0.25, 0.25], atol=1e-8)


def test_hn_independent_of_tau():
    v = np.random.default_rng(3).random(32)
    e = np.array([[0, 1, 2, 1], [1, 2, 3, 4]])
    assert np.allclose(hn_value(v, e, 1.0), hn_value(v, e, 0.4), atol=1e-7)
