"""Kiểm thử mạng chuyền bóng và centrality (Bước 1 Hybrid Centrality)."""
import numpy as np
import pandas as pd
import pytest

from xai_football.graphs.passing_network import (
    CENTRALITIES, all_team_centralities, build_passing_network, compute_centralities, minmax)


def _passes():
    rows = []
    def add(u, v, ok=True, n=1, team="A", match=1):
        for _ in range(n):
            rows.append(dict(match_id=match, team=team, type="Pass", pass_outcome="Complete" if ok else "Incomplete",
                             player_id=u, player=f"P{u}", pass_recipient_id=v, pass_recipient=f"P{v}",
                             x=0.5, y=0.5))
    add(1, 2, n=3); add(2, 1, n=2); add(2, 3, n=4); add(3, 1, n=1); add(1, 3, ok=False, n=5)
    add(5, 6, n=2, team="B")
    # một sự kiện không phải Pass -> bị bỏ qua
    rows.append(dict(match_id=1, team="A", type="Carry", pass_outcome=None, player_id=1, player="P1",
                     pass_recipient_id=np.nan, pass_recipient=None, x=0.5, y=0.5))
    return pd.DataFrame(rows)


def test_build_passing_network_weights():
    G = build_passing_network(_passes(), 1, "A")
    assert set(G.nodes) == {1, 2, 3}
    assert G[1][2]["weight"] == 3 and G[2][1]["weight"] == 2 and G[2][3]["weight"] == 4
    assert not G.has_edge(1, 3)  # pass hỏng không tạo cạnh
    assert G.nodes[1]["name"] == "P1"


def test_centralities_and_normalisation():
    G = build_passing_network(_passes(), 1, "A")
    c = compute_centralities(G).set_index("player_id")
    assert set(CENTRALITIES) <= set(c.columns)
    # weighted degree = tổng chuyền đi + đến
    assert c.loc[2, "weighted_degree"] == 3 + 2 + 4
    assert c.loc[1, "weighted_degree"] == 3 + 2 + 1
    assert c["pagerank"].sum() == pytest.approx(1.0)
    s = minmax(pd.Series([2.0, 4.0, 6.0]))
    assert list(s) == [0.0, 0.5, 1.0]
    assert list(minmax(pd.Series([3.0, 3.0]))) == [0.0, 0.0]


def test_all_team_centralities_norm_within_team():
    df = all_team_centralities(_passes())
    for (_, _), g in df.groupby(["match_id", "team"]):
        for c in CENTRALITIES:
            col = g[f"{c}_norm"]
            assert col.between(0, 1).all()
            if g[c].nunique() > 1:
                assert col.max() == 1.0 and col.min() == 0.0
    assert set(df["team"]) == {"A", "B"}
