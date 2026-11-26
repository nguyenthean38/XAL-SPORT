"""Kiểm thử Shapley chính xác: lời giải tay, đối xứng, người chơi vô dụng, tính hiệu quả, và hai hàm giá trị."""
import numpy as np
import pandas as pd
import pytest
import torch
from torch_geometric.data import Data

from xai_football.explain.shapley import (coalition_masks, coalition_values, efficiency_gap, graph_rows,
                                          player_match_scores, rebase, rows_to_frame, shapley_from_values,
                                          shapley_graph)
from xai_football.graphs.possession_graph import EDGE_FEATURES, GRAPH_FEATURES, NODE_FEATURES
from xai_football.models.gnn import GraphClassifier, apply_norm

F_N, F_E, F_U = len(NODE_FEATURES), len(EDGE_FEATURES), len(GRAPH_FEATURES)
UC = {c: i for i, c in enumerate(GRAPH_FEATURES)}


def _values(n, fn):
    """Bảng v [2^n] từ hàm fn(tập chỉ số người chơi)."""
    return np.array([fn({i for i in range(n) if code >> i & 1}) for code in range(1 << n)], dtype=float)


# ------------------------------ lõi tổ hợp ------------------------------ #
def test_additive_game_gives_each_player_own_value():
    w = [0.05, 0.15, 0.20, -0.07]
    v = _values(4, lambda S: 0.1 + sum(w[i] for i in S))
    assert shapley_from_values(v) == pytest.approx(w)


def test_hand_worked_three_player_game():
    # v(1)=v(2)=v(3)=0; v(12)=0.2; v(13)=0.3; v(23)=0.1; v(123)=0.6
    table = {(): 0, (0,): 0, (1,): 0, (2,): 0, (0, 1): 0.2, (0, 2): 0.3, (1, 2): 0.1, (0, 1, 2): 0.6}
    v = _values(3, lambda S: table[tuple(sorted(S))])
    # trung bình đóng góp biên qua 6 hoán vị
    assert shapley_from_values(v) == pytest.approx([0.25, 0.15, 0.20])


def test_symmetry_dummy_and_efficiency():
    # người 0 và 1 hoán đổi được; người 3 không đóng góp gì
    v = _values(4, lambda S: 0.3 * (0 in S and 1 in S) + 0.2 * (2 in S) + 0.1 * (2 in S and (0 in S or 1 in S)))
    phi = shapley_from_values(v)
    assert phi[0] == pytest.approx(phi[1])
    assert phi[3] == pytest.approx(0.0, abs=1e-12)
    assert efficiency_gap(phi, v) < 1e-12


def test_efficiency_on_random_games_up_to_eleven_players():
    rng = np.random.default_rng(0)
    for n in (1, 2, 5, 11):
        v = rng.random(1 << n)
        assert efficiency_gap(shapley_from_values(v), v) < 1e-10


def test_matches_permutation_definition():
    from itertools import permutations
    rng = np.random.default_rng(1)
    n = 4
    v = rng.random(1 << n)
    phi = np.zeros(n)
    perms = list(permutations(range(n)))
    for order in perms:
        code = 0
        for i in order:
            phi[i] += v[code | 1 << i] - v[code]
            code |= 1 << i
    assert shapley_from_values(v) == pytest.approx(phi / len(perms))


def test_masks_follow_binary_code():
    m = coalition_masks(3)
    assert m.shape == (8, 3) and not m[0].any() and m[-1].all()
    assert m[5].tolist() == [True, False, True]


def test_rejects_bad_length():
    with pytest.raises(ValueError):
        shapley_from_values(np.zeros(6))


# ------------------------------ hàm giá trị trên GNN ------------------------------ #
def _possession(seed=0, n=4, n_pass=7):
    """Đồ thị thô giống possession_to_graph: tỉ trọng cạnh tổng = 1, u nhất quán với các cạnh."""
    rng = np.random.default_rng(seed)
    pairs = [(0, 1), (1, 2), (2, 0), (2, 3), (1, 0)][: max(2, n)]
    pairs = [(a, b) for a, b in pairs if a < n and b < n]
    counts = rng.multinomial(n_pass - len(pairs), np.ones(len(pairs)) / len(pairs)) + 1
    ea = rng.random((len(pairs), F_E)).astype(np.float32)
    ea[:, EDGE_FEATURES.index("count")] = counts / n_pass
    done = np.array([rng.integers(0, c + 1) for c in counts])
    ea[:, EDGE_FEATURES.index("completion")] = done / counts
    u = rng.random(F_U).astype(np.float32)
    u[UC["n_passes"]], u[UC["n_players"]], u[UC["pass_completion"]] = n_pass / 30, n / 11, done.sum() / n_pass
    g = Data(x=torch.from_numpy(rng.random((n, F_N)).astype(np.float32)),
             edge_index=torch.tensor(pairs, dtype=torch.long).T, edge_attr=torch.from_numpy(ea),
             y=torch.tensor([1.0]), u=torch.from_numpy(u).unsqueeze(0))
    g.player_ids = torch.arange(100, 100 + n)
    g.match_id, g.possession, g.team, g.split = 9, seed, "A", "test"
    return g, counts, done


def _norm(seed=3):
    r = torch.Generator().manual_seed(seed)
    mk = lambda d: (torch.rand(d, generator=r), torch.rand(d, generator=r) + 0.5)
    (xm, xs), (em, es), (um, us) = mk(F_N), mk(F_E), mk(F_U)
    return {"x_mean": xm, "x_std": xs, "edge_mean": em, "edge_std": es, "u_mean": um, "u_std": us}


@pytest.fixture(scope="module")
def model():
    torch.manual_seed(0)
    m = GraphClassifier("gat", F_N, F_E, F_U, hidden=32, layers=2, heads=4).eval()
    for bn in m.norms:                       # thống kê BatchNorm khác mặc định để phép thử có nghĩa
        bn.running_mean.uniform_(-0.5, 0.5); bn.running_var.uniform_(0.5, 1.5)
    return m


def _predict(model, norm, g):
    h = apply_norm(g, norm)
    with torch.no_grad():
        return float(torch.sigmoid(model(h.x, h.edge_index, h.edge_attr, None, h.u))[0])


@pytest.mark.parametrize("mode", ["remove", "mean"])
def test_full_coalition_equals_model_prediction(model, mode):
    norm = _norm()
    g, _, _ = _possession(1)
    v = coalition_values(model, norm, g, mode=mode)
    assert len(v) == 16 and np.all((v >= 0) & (v <= 1))
    assert v[-1] == pytest.approx(_predict(model, norm, g), abs=1e-5)


@pytest.mark.parametrize("mode", ["remove", "mean"])
def test_chunking_does_not_change_values(model, mode):
    norm = _norm()
    g, _, _ = _possession(2)
    assert coalition_values(model, norm, g, mode, chunk=3) == pytest.approx(coalition_values(model, norm, g, mode), abs=1e-6)


def test_remove_mode_equals_explicit_induced_subgraph(model):
    """Nhóm {0, 2}: dựng tay đồ thị con (chỉ còn cạnh 2→0) với đặc trưng tính lại, so với coalition_values."""
    norm = _norm()
    g, counts, done = _possession(4, n=4, n_pass=9)
    keep = [0, 2]
    e = [k for k, (a, b) in enumerate(g.edge_index.T.tolist()) if a in keep and b in keep]
    assert len(e) == 1
    sub = Data(x=g.x[keep], edge_index=torch.tensor([[1], [0]]), edge_attr=g.edge_attr[e].clone(), u=g.u.clone())
    sub.edge_attr[:, EDGE_FEATURES.index("count")] = 1.0
    sub.u[0, UC["n_players"]] = 2 / 11
    sub.u[0, UC["n_passes"]] = counts[e[0]] / 30
    sub.u[0, UC["pass_completion"]] = done[e[0]] / counts[e[0]]
    v = coalition_values(model, norm, g, mode="remove")
    assert v[0b0101] == pytest.approx(_predict(model, norm, sub), abs=1e-5)


def test_remove_mode_empty_coalition_uses_context_only(model):
    norm = _norm()
    g, _, _ = _possession(5)
    u = g.u.clone()
    u[0, [UC["n_players"], UC["n_passes"], UC["pass_completion"]]] = 0.0
    un = (u - norm["u_mean"]) / norm["u_std"]
    with torch.no_grad():
        expect = float(torch.sigmoid(model.head(torch.cat([torch.zeros(1, 2 * model.hidden), un], 1))).view(-1)[0])
    assert coalition_values(model, norm, g, mode="remove")[0] == pytest.approx(expect, abs=1e-6)


def test_mean_mode_absent_players_carry_training_mean(model):
    """Nhóm {1}: mọi đỉnh khác và mọi cạnh về trung bình (0 sau chuẩn hoá), cấu trúc và u giữ nguyên."""
    norm = _norm()
    g, _, _ = _possession(6)
    h = apply_norm(g, norm)
    h.x[[0, 2, 3]] = 0.0
    h.edge_attr[:] = 0.0
    with torch.no_grad():
        expect = float(torch.sigmoid(model(h.x, h.edge_index, h.edge_attr, None, h.u))[0])
    assert coalition_values(model, norm, g, mode="mean")[0b0010] == pytest.approx(expect, abs=1e-5)


@pytest.mark.parametrize("mode", ["remove", "mean"])
def test_shapley_graph_is_efficient_and_tabulates(model, mode):
    norm = _norm()
    g, _, _ = _possession(7)
    res = shapley_graph(model, norm, g, mode=mode)
    assert res["gap"] < 1e-10
    assert res["phi"].sum() == pytest.approx(res["v_full"] - res["v_empty"], abs=1e-10)
    df = rows_to_frame(graph_rows(g, res))
    assert df.player_id.tolist() == [100, 101, 102, 103] and (df.n_players == 4).all()
    assert df.phi.sum() == pytest.approx(df.y_hat.iloc[0] - df.v_empty.iloc[0])


def test_capped_pass_count_is_recovered(model):
    """n_passes bị cắt ở 2 (≥ 60 đường chuyền): vẫn khôi phục được số đường chuyền để v(N) khớp mô hình."""
    norm = _norm()
    g, _, _ = _possession(8, n=4, n_pass=73)
    g.u[0, UC["n_passes"]] = 2.0
    v = coalition_values(model, norm, g, mode="remove")
    assert v[-1] == pytest.approx(_predict(model, norm, g), abs=1e-5)


def test_rebase_shifts_evenly_and_keeps_order():
    df = pd.DataFrame({"match_id": 1, "possession": [1, 1, 1, 2, 2], "team": "A", "player_id": [1, 2, 3, 1, 2],
                       "phi": [0.1, 0.2, 0.0, 0.05, -0.05], "n_players": [3, 3, 3, 2, 2],
                       "y_hat": [0.5, 0.5, 0.5, 0.2, 0.2], "v_empty": [0.2, 0.2, 0.2, 0.2, 0.2]})
    out = rebase(df, 0.1)
    for _, g in out.groupby("possession"):
        assert g.phi.sum() == pytest.approx(g.y_hat.iloc[0] - 0.1)
    assert (out.phi.rank().to_numpy()[:3] == df.phi.rank().to_numpy()[:3]).all()
    s = player_match_scores(out)
    assert s.loc[s.player_id == 1, "shap_raw"].iloc[0] == pytest.approx(out.phi[[0, 3]].sum())
    assert s.loc[s.player_id == 1, "shap_n_poss"].iloc[0] == 2


# --------------------------------------------------------------------------- #
# Chỉ số tương tác Shapley giữa hai người chơi
# --------------------------------------------------------------------------- #
def _game(n, fn):
    """Bảng v [2^n] từ hàm fn(tập người chơi có mặt)."""
    return np.array([fn({i for i in range(n) if code >> i & 1}) for code in range(1 << n)], dtype=float)


def test_interaction_zero_for_additive_game():
    from xai_football.explain.shapley import interaction_from_values
    w = [0.1, 0.3, 0.05, 0.2]
    v = _game(4, lambda S: 0.07 + sum(w[i] for i in S))
    assert np.allclose(interaction_from_values(v), 0.0, atol=1e-12)


def test_interaction_pure_pair_synergy():
    from xai_football.explain.shapley import interaction_from_values
    v = _game(3, lambda S: 1.0 if {0, 1} <= S else 0.0)     # chỉ có giá trị khi cả 0 và 1 cùng có mặt
    inter = interaction_from_values(v)
    assert np.isclose(inter[0, 1], 1.0) and np.isclose(inter[1, 0], 1.0)
    assert np.isclose(inter[0, 2], 0.0) and np.isclose(inter[1, 2], 0.0)
    assert np.allclose(np.diag(inter), 0.0)


def test_interaction_negative_for_substitutes():
    from xai_football.explain.shapley import interaction_from_values
    v = _game(2, lambda S: 1.0 if S else 0.0)               # một trong hai người là đủ
    assert np.isclose(interaction_from_values(v)[0, 1], -1.0)


def test_interaction_two_additive_game_recovers_shapley():
    """Trò chơi chỉ có hiệu ứng đơn và hiệu ứng cặp: φ_i = a_i + ½·Σ_j I_ij và I_ij = b_ij."""
    from xai_football.explain.shapley import interaction_from_values, shapley_from_values
    rng = np.random.default_rng(0)
    n = 5
    a = rng.normal(size=n)
    b = np.triu(rng.normal(size=(n, n)), 1)
    v = _game(n, lambda S: sum(a[i] for i in S) + sum(b[i, j] for i in S for j in S if i < j))
    inter = interaction_from_values(v)
    assert np.allclose(inter, b + b.T, atol=1e-10)
    assert np.allclose(shapley_from_values(v), a + 0.5 * inter.sum(1), atol=1e-10)


def test_interaction_single_player():
    from xai_football.explain.shapley import interaction_from_values
    assert interaction_from_values(np.array([0.1, 0.4])).shape == (1, 1)
