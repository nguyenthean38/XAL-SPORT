"""Kiểm thử VAEP-lite: hàm gắn nhãn vector hoá và giá trị hành động không NaN."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.baselines.vaep_lite import VaepLite, _action_frame, _features, _labels  # noqa: E402


def _events(rows, match_id=1):
    """Tạo DataFrame sự kiện tối thiểu từ danh sách (team, type, x, y, possession)."""
    df = pd.DataFrame(rows, columns=["team", "type", "x", "y", "possession"])
    n = len(df)
    df["match_id"] = match_id
    df["index"] = np.arange(1, n + 1)
    df["period"] = 1
    df["timestamp"] = [f"00:00:{i:02d}.000" for i in range(n)]
    df["minute"] = 0
    df["second"] = np.arange(n)
    df["player_id"] = (100 + np.arange(n)).astype(float)
    df["player"] = [f"P{i}" for i in range(n)]
    df["possession_team"] = df["team"]
    df["end_x"] = df["x"] + 0.05
    df["end_y"] = df["y"]
    df["pass_outcome"] = np.where(df["type"] == "Pass", "Complete", None)
    df["under_pressure"] = False
    df["dist_goal"] = 1 - df["x"]
    df["angle_goal"] = 0.3
    return df


def test_labels_small_frame():
    # 6 hành động, 1 cú sút của đội A ở vị trí 4 (0-based), horizon = 2:
    #   0 A Pass   -> 4-0=4 > 2  -> 0
    #   1 A Carry  -> 4-1=3 > 2  -> 0
    #   2 B Pass   -> đội B, không có cú sút của B -> 0
    #   3 A Pass   -> 4-3=1 <= 2 -> 1
    #   4 A Shot   -> chính cú sút -> 1
    #   5 B Carry  -> 0
    rows = [("A", "Pass", 0.3, 0.5, 1), ("A", "Carry", 0.4, 0.5, 1), ("B", "Pass", 0.5, 0.5, 2),
            ("A", "Pass", 0.6, 0.5, 3), ("A", "Shot", 0.9, 0.5, 3), ("B", "Carry", 0.2, 0.5, 4)]
    ev = _action_frame(_events(rows))
    y = _labels(ev, horizon=2)
    assert y.tolist() == [0, 0, 0, 1, 1, 0]
    # horizon lớn: mọi hành động của A trước cú sút đều dương, B vẫn 0 (không gán cho đối phương)
    assert _labels(ev, horizon=10).tolist() == [1, 1, 0, 1, 1, 0]
    # horizon = 0: chỉ chính cú sút
    assert _labels(ev, horizon=0).tolist() == [0, 0, 0, 0, 1, 0]


def test_labels_do_not_cross_matches():
    # Cú sút ở trận 2 không được gán cho hành động cuối trận 1 (dù cùng tên đội, vị trí kề nhau).
    m1 = _events([("A", "Pass", 0.3, 0.5, 1), ("A", "Carry", 0.4, 0.5, 1)], match_id=1)
    m2 = _events([("A", "Shot", 0.9, 0.5, 1), ("A", "Pass", 0.5, 0.5, 2)], match_id=2)
    ev = _action_frame(pd.concat([m1, m2], ignore_index=True))
    assert _labels(ev, horizon=5).tolist() == [0, 0, 1, 0]


def test_labels_matches_naive_loop():
    """So với vòng lặp O(n·horizon) tham chiếu trên dữ liệu ngẫu nhiên."""
    rng = np.random.default_rng(0)
    n = 300
    types = rng.choice(["Pass", "Carry", "Shot"], size=n, p=[0.6, 0.3, 0.1])
    teams = rng.choice(["A", "B"], size=n)
    rows = [(t, ty, 0.5, 0.5, 1) for t, ty in zip(teams, types)]
    ev = _action_frame(_events(rows))
    ev.loc[150:, "match_id"] = 2  # hai trận nối tiếp
    horizon = 4
    is_shot, team, match = (ev["type"] == "Shot").to_numpy(), ev["team"].to_numpy(), ev["match_id"].to_numpy()
    ref = np.zeros(n, dtype=int)
    for i in range(n):
        for j in range(i, min(n, i + horizon + 1)):
            if match[j] != match[i]:
                break
            if is_shot[j] and team[j] == team[i]:
                ref[i] = 1
                break
    assert np.array_equal(_labels(ev, horizon), ref)


def test_features_shape_and_nan_context():
    rows = [("A", "Pass", 0.3, 0.5, 1), ("A", "Carry", 0.4, 0.5, 1), ("B", "Pass", 0.5, 0.5, 2)]
    ev = _action_frame(_events(rows))
    X = _features(ev, n_prev=2)
    assert X.shape[0] == 3
    # hàng đầu không có ngữ cảnh -> đặc trưng prev là NaN; đặc trưng bản thân không NaN
    assert np.isnan(X[0, 14:]).all() and not np.isnan(X[0, :14]).any()
    assert not np.isnan(X[2]).any()


def test_action_values_no_nan_and_possession_scores():
    rng = np.random.default_rng(1)
    n = 400
    types = rng.choice(["Pass", "Carry", "Shot", "Ball Receipt*"], size=n, p=[0.5, 0.3, 0.05, 0.15])
    teams = rng.choice(["A", "B"], size=n)
    poss_ids = np.cumsum(rng.random(n) < 0.1) + 1
    rows = [(t, ty, float(x), 0.5, int(p)) for t, ty, x, p in zip(teams, types, rng.random(n), poss_ids)]
    ev = _events(rows)
    ev.loc[ev["type"] != "Pass", "pass_outcome"] = None
    model = VaepLite(horizon=5, seed=0)
    model.model.set_params(max_iter=20, early_stopping=False, min_samples_leaf=5)
    model.fit(ev)
    av = model.action_values(ev)
    assert len(av) == n
    assert not av["p_shot"].isna().any() and not av["vaep_value"].isna().any()
    assert ((av["p_shot"] >= 0) & (av["p_shot"] <= 1)).all()
    # hành động đầu tiên của possession: V(a) = P(sút | sau a)
    first = av.groupby(["match_id", "team", "possession"]).head(1)
    assert np.allclose(first["vaep_value"], first["p_shot"])

    poss = pd.DataFrame({"match_id": 1, "possession": [1, 2], "first_shot_index": [np.nan, 3.0]})
    s = model.possession_scores_from_actions(av, poss)
    assert s.shape[0] == 2 and {"vaep_max", "vaep_sum"} <= set(s.columns)
    assert not s[["vaep_max", "vaep_sum"]].isna().any().any()
    # possession 2 chỉ dùng hành động có index < 3
    used = av[(av["possession"] == 2) & (av["index"] < 3) & (av["team"] == av["possession_team"])]
    expected = used["p_shot"].max() if len(used) else 0.0
    assert s.loc[s["possession"] == 2, "vaep_max"].iloc[0] == pytest.approx(expected)
