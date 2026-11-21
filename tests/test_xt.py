"""Kiểm thử baseline Expected Threat."""
import numpy as np
import pandas as pd
import pytest

from xai_football.baselines.xt import ExpectedThreat


def _events():
    """Hai ô: ô xa (x=0.1) chỉ di chuyển sang ô gần (x=0.9); ô gần sút 50% và ghi bàn 50% số cú sút."""
    rows = []
    for _ in range(10):
        rows.append(dict(type="Pass", pass_outcome="Complete", x=0.1, y=0.5, end_x=0.9, end_y=0.5, player_id=1,
                         match_id=1, team="A"))
    for _ in range(5):
        rows.append(dict(type="Shot", pass_outcome=None, x=0.9, y=0.5, end_x=np.nan, end_y=np.nan, player_id=2,
                         match_id=1, team="A", shot_outcome="Goal"))
    for _ in range(5):
        rows.append(dict(type="Shot", pass_outcome=None, x=0.9, y=0.5, end_x=np.nan, end_y=np.nan, player_id=2,
                         match_id=1, team="A", shot_outcome="Saved"))
    for _ in range(10):
        rows.append(dict(type="Carry", pass_outcome=None, x=0.9, y=0.5, end_x=0.9, end_y=0.5, player_id=2,
                         match_id=1, team="A"))
    df = pd.DataFrame(rows)
    df["shot_outcome"] = df.get("shot_outcome")
    return df


def test_xt_values_follow_markov_logic():
    xt = ExpectedThreat(grid_x=2, grid_y=1, n_iter=100).fit(_events())
    far, near = xt.value([0.1], [0.5])[0], xt.value([0.9], [0.5])[0]
    # ô gần: s=0.5, g=0.5, m=0.5 và tự chuyển về chính nó -> xT = 0.25 + 0.5·xT => 0.5
    assert near == pytest.approx(0.5, abs=1e-6)
    # ô xa: không sút, 100% di chuyển sang ô gần -> xT = xT(gần)
    assert far == pytest.approx(near, abs=1e-6)
    assert np.all(xt.xt >= 0) and np.all(xt.xt <= 1)


def test_action_delta_and_player_contributions():
    ev = _events()
    xt = ExpectedThreat(grid_x=2, grid_y=1, n_iter=100).fit(ev)
    delta = xt.action_delta(ev)
    # cú sút và pass hỏng không có ΔxT; pass thành công từ xa -> gần có Δ = 0 (vì hai ô bằng nhau)
    assert (delta[ev.type == "Shot"] == 0).all()
    contrib = xt.player_contributions(ev)
    assert set(contrib.columns) == {"match_id", "team", "player_id", "xt_contrib"}
    assert len(contrib) == 2

