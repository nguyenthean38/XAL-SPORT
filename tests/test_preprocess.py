"""Kiểm thử pipeline tiền xử lý trên dữ liệu nhỏ tự tạo."""
import json

import numpy as np
import pandas as pd
import pytest

from xai_football.data.preprocess import (
    handle_missing_values, label_target, normalize_coordinates, split_by_match)


def _events():
    """2 trận, mỗi trận 1–2 possession; possession 1 trận 1 có cú sút."""
    rows = [
        # match 1, possession 1 (đội A): pass, carry, shot (ghi bàn)
        dict(match_id=1, possession=1, possession_team="A", team="A", player_id=10, player="P10", index=1, period=1,
             timestamp="00:00:01", minute=0, second=1, type="Pass", location=json.dumps([60, 40]),
             pass_end_location=json.dumps([80, 40]), pass_outcome=None, pass_recipient_id=11, shot_outcome=None,
             shot_statsbomb_xg=None),
        dict(match_id=1, possession=1, possession_team="A", team="A", player_id=11, player="P11", index=2, period=1,
             timestamp="00:00:03", minute=0, second=3, type="Carry", location=json.dumps([80, 40]),
             carry_end_location=None, pass_outcome=None, shot_outcome=None, shot_statsbomb_xg=None),
        dict(match_id=1, possession=1, possession_team="A", team="A", player_id=11, player="P11", index=3, period=1,
             timestamp="00:00:05", minute=0, second=5, type="Shot", location=json.dumps([110, 42]),
             shot_end_location=json.dumps([120, 40]), pass_outcome=None, shot_outcome="Goal", shot_statsbomb_xg=0.3),
        # match 1, possession 2 (đội B): pass hỏng
        dict(match_id=1, possession=2, possession_team="B", team="B", player_id=20, player="P20", index=4, period=1,
             timestamp="00:00:10", minute=0, second=10, type="Pass", location=json.dumps([30, 20]),
             pass_end_location=json.dumps([50, 20]), pass_outcome="Incomplete", pass_recipient_id=21,
             shot_outcome=None, shot_statsbomb_xg=None),
        # match 2, possession 1 (đội A): sự kiện on-ball không có toạ độ -> bị loại
        dict(match_id=2, possession=1, possession_team="A", team="A", player_id=10, player="P10", index=1, period=1,
             timestamp="00:00:01", minute=0, second=1, type="Pass", location=None,
             pass_end_location=None, pass_outcome=None, pass_recipient_id=11, shot_outcome=None, shot_statsbomb_xg=None),
        dict(match_id=2, possession=1, possession_team="A", team="A", player_id=11, player="P11", index=2, period=1,
             timestamp="00:00:02", minute=0, second=2, type="Pass", location=json.dumps([121, -1]),
             pass_end_location=json.dumps([70, 30]), pass_outcome=None, pass_recipient_id=10, shot_outcome=None,
             shot_statsbomb_xg=None),
    ]
    df = pd.DataFrame(rows)
    for c in ("carry_end_location", "shot_end_location", "under_pressure", "pass_cross", "pass_through_ball",
              "pass_switch", "pass_shot_assist", "pass_goal_assist", "duration", "pass_length", "pass_angle",
              "dribble_outcome", "duel_outcome", "interception_outcome", "ball_receipt_outcome", "pass_recipient",
              "play_pattern", "possession_team_id"):
        if c not in df.columns:
            df[c] = None
    return df


def test_normalize_coordinates_range_and_clip():
    ev = normalize_coordinates(_events())
    assert ev["x"].dropna().between(0, 1).all() and ev["y"].dropna().between(0, 1).all()
    # 121 bị kẹp về 120 -> x = 1 ; -1 bị kẹp về 0 -> y = 0
    r = ev[(ev.match_id == 2) & (ev["index"] == 2)].iloc[0]
    assert r.x == pytest.approx(1.0) and r.y == pytest.approx(0.0)
    # end location theo loại sự kiện
    p = ev[(ev.match_id == 1) & (ev["index"] == 1)].iloc[0]
    assert p.end_x == pytest.approx(80 / 120)
    assert not np.isnan(ev[(ev.match_id == 1) & (ev["index"] == 3)].iloc[0].end_x)  # shot có end


def test_handle_missing_values_semantics():
    ev = handle_missing_values(normalize_coordinates(_events()))
    # pass_outcome rỗng -> Complete, Incomplete giữ nguyên
    passes = ev[ev.type == "Pass"]
    assert set(passes.pass_outcome) == {"Complete", "Incomplete"}
    # carry thiếu end -> lấy toạ độ sự kiện kế tiếp cùng possession (cú sút tại x=110)
    carry = ev[(ev.type == "Carry")].iloc[0]
    assert carry.end_x == pytest.approx(110 / 120)
    # sự kiện on-ball không có toạ độ bị loại
    assert len(ev[(ev.match_id == 2) & (ev["index"] == 1)]) == 0
    # không còn pass/carry thiếu toạ độ kết thúc
    assert ev[ev.type.isin(["Pass", "Carry"])]["end_x"].notna().all()
    # cờ boolean không còn None
    assert ev["under_pressure"].map(lambda v: isinstance(v, (bool, np.bool_))).all()


def test_label_target_shot_and_goal():
    ev = handle_missing_values(normalize_coordinates(_events()))
    poss = label_target(ev, "shot")
    row = poss[(poss.match_id == 1) & (poss.possession == 1)].iloc[0]
    assert row.y == 1 and row.has_goal and row.first_shot_index == 3 and row.n_passes == 1
    row2 = poss[(poss.match_id == 1) & (poss.possession == 2)].iloc[0]
    assert row2.y == 0 and np.isnan(row2.first_shot_index)
    poss_goal = label_target(ev, "goal")
    assert poss_goal["y"].sum() == 1
    with pytest.raises(ValueError):
        label_target(ev, "assist")


def test_split_by_match_is_disjoint_and_reproducible():
    ids = list(range(100, 151))
    s1 = split_by_match(ids, 0.7, 0.15, 0.15, seed=42)
    s2 = split_by_match(ids, 0.7, 0.15, 0.15, seed=42)
    assert s1 == s2
    all_ids = s1["train"] + s1["val"] + s1["test"]
    assert sorted(all_ids) == ids and len(set(all_ids)) == len(ids)
    assert len(s1["train"]) == 36 and len(s1["val"]) == 8 and len(s1["test"]) == 7
    with pytest.raises(ValueError):
        split_by_match(ids, 0.8, 0.15, 0.15)


def test_label_target_symmetric_cut():
    """cut_index phải bỏ cú sút và các hành động thất bại ở cuối, ở cả hai lớp."""
    ev = handle_missing_values(normalize_coordinates(_events()))
    poss = label_target(ev, "shot", symmetric_cut=True)
    pos_row = poss[(poss.match_id == 1) & (poss.possession == 1)].iloc[0]
    # hành động thành công cuối trước cú sút là Carry (index 2) -> cut_index = 3 (loại cú sút index 3)
    assert pos_row.cut_index == 3
    neg_row = poss[(poss.match_id == 1) & (poss.possession == 2)].iloc[0]
    # possession chỉ có 1 đường chuyền hỏng -> không còn hành động thành công -> cut_index = index nhỏ nhất (rỗng)
    assert neg_row.cut_index == 4
    poss_old = label_target(ev, "shot", symmetric_cut=False)
    assert poss_old[(poss_old.match_id == 1) & (poss_old.possession == 1)].iloc[0].cut_index == 3
    assert np.isinf(poss_old[(poss_old.match_id == 1) & (poss_old.possession == 2)].iloc[0].cut_index)


def test_drop_shootout_removes_only_period_5():
    from xai_football.data.preprocess import drop_shootout
    ev = pd.DataFrame({"match_id": [1, 1, 1, 1, 2], "period": [1, 4, 5, 5, 2],
                       "type": ["Pass", "Shot", "Shot", "Half Start", "Shot"]})
    out = drop_shootout(ev)
    assert out["period"].tolist() == [1, 4, 2]                  # phạt đền trong trận (period 1–4) vẫn giữ
    assert out.index.tolist() == [0, 1, 2]
    assert drop_shootout(out).equals(out)                       # không có luân lưu thì không đổi
