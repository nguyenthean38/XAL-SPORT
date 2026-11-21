"""Kiểm thử công thức Hybrid Centrality."""
import numpy as np
import pandas as pd
import pytest

from xai_football.hybrid import alpha_search, assemble, hybrid_centrality, xai_scores


def test_xai_scores_sums_both_endpoints_and_normalises():
    ei = pd.DataFrame({
        "match_id": [1, 1, 1, 1], "possession": [1, 1, 2, 2], "team": ["A"] * 4,
        "src_player_id": [10, 11, 10, 12], "dst_player_id": [11, 12, 12, 12],
        "w_e": [0.5, 0.5, 1.0, 0.0], "y_hat": [0.8, 0.8, 0.2, 0.2],
    })
    out = xai_scores(ei).set_index("player_id")
    # p10: 0.8*0.5 (s1, chuyền) + 0.2*1.0 (s2, chuyền) = 0.6
    # p11: 0.8*0.5 (nhận) + 0.8*0.5 (chuyền) = 0.8
    # p12: 0.8*0.5 (nhận, s1) + 0.2*1.0 (nhận, s2) + self-loop w=0 -> 0.6
    assert out.loc[10, "xai_raw"] == pytest.approx(0.6)
    assert out.loc[11, "xai_raw"] == pytest.approx(0.8)
    assert out.loc[12, "xai_raw"] == pytest.approx(0.6)
    assert out["xai_norm"].max() == 1.0 and out["xai_norm"].min() == 0.0
    assert out.loc[10, "n_possessions"] == 2


def test_hybrid_extremes():
    c = np.array([0.0, 0.5, 1.0]); x = np.array([1.0, 0.0, 0.5])
    assert np.allclose(hybrid_centrality(c, x, 1.0), c)
    assert np.allclose(hybrid_centrality(c, x, 0.0), x)
    assert np.allclose(hybrid_centrality(c, x, 0.5), [0.5, 0.25, 0.75])
    with pytest.raises(ValueError):
        hybrid_centrality(c, x, 1.5)


def test_alpha_search_prefers_informative_component():
    rng = np.random.default_rng(0)
    rows = []
    for m in range(6):
        for t in ("A", "B"):
            target = rng.random(11)
            rows.append(pd.DataFrame({
                "match_id": m, "team": t, "player_id": np.arange(11),
                "c_norm": rng.random(11),                 # nhiễu
                "xai_norm": target + 0.05 * rng.random(11),  # gần như nhãn
                "xg_xa": target,
            }))
    df = pd.concat(rows, ignore_index=True)
    a, table = alpha_search(df, "xg_xa", step=0.25)
    assert list(table["alpha"]) == [0.0, 0.25, 0.5, 0.75, 1.0]
    assert a <= 0.25  # thành phần XAI mang thông tin -> α nhỏ
    assert table.loc[table.alpha == 0.0, "rho_val_mean"].iloc[0] > table.loc[table.alpha == 1.0, "rho_val_mean"].iloc[0]


def test_assemble_filters_minutes_and_renormalises():
    cent = pd.DataFrame({
        "match_id": [1, 1, 1], "team": ["A"] * 3, "player_id": [10, 11, 12], "player": ["a", "b", "c"],
        "position_group": ["DEF", "MID", "FWD"], "split": ["test"] * 3,
        "pagerank_norm": [1.0, 0.5, 0.0], "xg_xa": [0.1, 0.2, 0.3], "xt_contrib": [0.1, 0.1, 0.1],
    })
    xai = pd.DataFrame({"match_id": [1, 1], "team": ["A", "A"], "player_id": [10, 12],
                        "xai_raw": [0.2, 0.6], "n_possessions": [2, 3]})
    mins = pd.DataFrame({"match_id": [1, 1, 1], "team": ["A"] * 3, "player_id": [10, 11, 12], "minutes": [90, 10, 90]})
    df = assemble(cent, xai, mins, min_minutes=30)
    assert list(df["player_id"]) == [10, 12]
    assert list(df["c_norm"]) == [1.0, 0.0] and list(df["xai_norm"]) == [0.0, 1.0]
    df_all = assemble(cent, xai, None)
    assert df_all.loc[df_all.player_id == 11, "xai_raw"].iloc[0] == 0.0
