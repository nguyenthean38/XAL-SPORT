"""Kiểm thử các chỉ số so sánh: xGChain / xGBuildup, kiểm định ghép cặp, độ ổn định, phép thử xoá cầu thủ."""
import numpy as np
import pandas as pd
import pytest

from xai_football.credit import (chain_scores, deletion_drops, finishing_mask, paired_test, per_team_rho,
                                 split_half_stability)


def _events():
    """Một possession có sút (xG 0.4): 1 chuyền cho 2, 2 dẫn bóng rồi chuyền quyết định cho 3, 3 nhận – dẫn – sút.
    Một possession không sút của cùng đội, và một sự kiện của đối thủ chen vào (không được tính)."""
    rows = [
        ("a", 1, 10, "Pass", None, None), ("b", 2, 10, "Ball Receipt*", None, None), ("c", 2, 10, "Carry", None, None),
        ("d", 2, 10, "Pass", None, None), ("e", 3, 10, "Ball Receipt*", None, None), ("f", 3, 10, "Carry", None, None),
        ("g", 3, 10, "Shot", 0.4, "d"),
        ("h", 1, 11, "Pass", None, None), ("i", 4, 11, "Ball Receipt*", None, None),
    ]
    ev = pd.DataFrame(rows, columns=["id", "player_id", "possession", "type", "shot_statsbomb_xg", "shot_key_pass_id"])
    ev["match_id"], ev["team"], ev["possession_team"], ev["period"] = 7, "A", "A", 1
    ev["index"] = range(1, len(ev) + 1)
    ev["timestamp"] = [f"00:00:{i:02d}.000" for i in range(len(ev))]
    ev["pass_shot_assist"] = ev["id"] == "d"
    ev["pass_goal_assist"] = False
    opp = ev.iloc[[0]].assign(id="z", player_id=99, team="B", index=100)        # đối thủ trong possession của A
    return pd.concat([ev, opp], ignore_index=True)


def test_finishing_mask_marks_shot_key_pass_and_shooter_run():
    ev = _events()
    g = ev[(ev.possession == 10) & (ev.team == "A")]
    assert finishing_mask(g).tolist() == [False, False, False, True, True, True, True]


def test_chain_and_buildup_follow_statsbomb_definition():
    s = chain_scores(_events()).set_index("player_id")
    assert set(s.index) == {1, 2, 3}                       # cầu thủ 4 chỉ ở possession không sút; 99 là đối thủ
    assert s.xgchain.tolist() == pytest.approx([0.4, 0.4, 0.4])
    # 1 và 2 tham gia phần xây dựng; 3 chỉ nhận đường chuyền quyết định rồi sút → không có buildup
    assert s.loc[1, "xgbuildup"] == pytest.approx(0.4) and s.loc[2, "xgbuildup"] == pytest.approx(0.4)
    assert s.loc[3, "xgbuildup"] == 0.0


def test_per_team_rho_and_paired_test():
    rng = np.random.default_rng(0)
    rows = []
    for m in range(12):
        t = rng.random(8)
        for p in range(8):
            rows.append({"match_id": m, "team": "A", "player_id": p, "target": t[p], "good": t[p] + 0.05 * rng.normal(),
                         "bad": rng.random()})
    df = pd.DataFrame(rows)
    r_good, r_bad = per_team_rho(df, "good", "target"), per_team_rho(df, "bad", "target")
    assert len(r_good) == 12 and r_good.mean() > 0.8
    t = paired_test(r_good, r_bad)
    assert t["n_pairs"] == 12 and t["diff_mean"] > 0 and t["ci_low"] > 0 and t["wilcoxon_p"] < 0.01
    assert paired_test(r_good, r_good)["wilcoxon_p"] == 1.0


def test_split_half_stability_separates_signal_from_noise():
    rng = np.random.default_rng(1)
    rows = []
    for p in range(60):
        skill = rng.random()
        for m in range(6):
            rows.append({"player_id": p, "match_id": m, "minutes": 90.0, "stable": skill + 0.02 * rng.normal(),
                         "noise": rng.random()})
    rows += [{"player_id": 999, "match_id": 0, "minutes": 90.0, "stable": 5.0, "noise": 5.0}]   # < 4 trận → loại
    s = split_half_stability(pd.DataFrame(rows), ["stable", "noise"], n_boot=200).set_index("column")
    assert s.loc["stable", "n_players"] == 60
    assert s.loc["stable", "rho_split_half"] > 0.9 and abs(s.loc["noise", "rho_split_half"]) < 0.4


def test_deletion_drops_on_additive_game():
    w = np.array([0.30, 0.05, 0.10, 0.02])
    v = np.array([0.1 + sum(w[i] for i in range(4) if c >> i & 1) for c in range(16)])
    d = deletion_drops(v, {"true": w, "reversed": -w}, k=1)
    assert d["true"] == pytest.approx(0.30) and d["oracle"] == pytest.approx(0.30)
    assert d["random"] == pytest.approx(w.mean()) and d["least_true"] == pytest.approx(0.02)
    assert d["reversed"] == pytest.approx(0.02)
    d2 = deletion_drops(v, {"true": w}, k=2)
    assert d2["true"] == pytest.approx(0.40) and d2["random"] == pytest.approx(2 * w.mean())


# --------------------------------------------------------------------------- #
# Độ ổn định: quy về 90 phút theo từng cột, và kiểm định hiệu độ ổn định
# --------------------------------------------------------------------------- #
def _stability_frame(seed=0, n_players=40, n_matches=6):
    """Mỗi cầu thủ có một mức năng lực cố định; ``good`` = năng lực + nhiễu nhỏ, ``noisy`` = nhiễu thuần."""
    rng = np.random.default_rng(seed)
    rows = []
    for p in range(n_players):
        skill = rng.normal()
        for m in range(n_matches):
            minutes = float(rng.integers(45, 95))
            rows.append({"player_id": p, "match_id": m, "minutes": minutes,
                         "good": (skill + 0.1 * rng.normal()) * minutes / 90.0, "noisy": rng.normal(), "flat": skill})
    return pd.DataFrame(rows)


def test_split_half_stability_per90_per_column():
    from xai_football.credit import split_half_stability
    df = _stability_frame()
    both = split_half_stability(df, ["good", "flat"], per90={"good"}, n_boot=50).set_index("column")
    assert bool(both.loc["good", "per90"]) and not bool(both.loc["flat", "per90"])
    assert both.loc["flat", "rho_split_half"] == pytest.approx(1.0)        # điểm không đổi giữa các trận, không chia theo phút
    assert both.loc["good", "rho_split_half"] > 0.9
    all90 = split_half_stability(df, ["flat"], per90=True, n_boot=50).set_index("column")
    assert all90.loc["flat", "rho_split_half"] < 1.0                        # chia điểm không cộng dồn cho số phút làm méo thứ hạng


def test_stability_difference_sign_and_ci():
    from xai_football.credit import stability_difference
    df = _stability_frame(seed=1)
    d = stability_difference(df, "good", "noisy", n_boot=300)
    assert d["diff"] > 0.5 and d["ci_low"] > 0 and d["p_boot"] < 0.05 and d["n_players"] == 40
    same = stability_difference(df, "good", "good", n_boot=100)
    assert same["diff"] == pytest.approx(0.0) and same["ci_low"] == pytest.approx(0.0) and same["ci_high"] == pytest.approx(0.0)
