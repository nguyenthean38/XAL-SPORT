"""Tiện ích làm việc với possession và thống kê cầu thủ theo trận.

* ``possession_events`` / ``iter_possessions``: lấy chuỗi sự kiện của đội giữ bóng trong 1
  possession, **cắt tại ``cut_index``** (bỏ cú sút và các hành động thất bại ở cuối – xem
  ``preprocess.label_target``) để đặc trưng không chứa thông tin của nhãn.
* ``player_match_xg_xa``: nhãn định lượng khách quan (xG + xA) của từng cầu thủ
  theo trận – dùng để tối ưu α của Hybrid Centrality.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ACTION_TYPES = ("Pass", "Carry", "Dribble", "Ball Receipt*", "Shot")

POSITION_GROUPS = ("GK", "DEF", "MID", "FWD")


def cut_bound(row) -> float:
    """Cận trên (loại trừ) của ``index`` sự kiện được dùng làm đặc trưng của possession.

    Ưu tiên ``cut_index`` (cắt đối xứng, xem ``preprocess.label_target``); nếu không có thì dùng
    ``first_shot_index``; nếu cả hai thiếu → +inf (giữ toàn bộ). Chấp nhận namedtuple/Series/dict.
    """
    for key in ("cut_index", "first_shot_index"):
        v = row.get(key) if isinstance(row, dict) else getattr(row, key, None)
        if v is None:
            continue
        try:
            v = float(v)
        except (TypeError, ValueError):
            continue
        if not np.isnan(v):
            return v
    return float("inf")



def position_group(position: str | None) -> str:
    """Gom vị trí StatsBomb thành 4 nhóm."""
    if not isinstance(position, str):
        return "MID"
    p = position.lower()
    if "goalkeeper" in p:
        return "GK"
    if "back" in p:
        return "DEF"
    if "midfield" in p:
        return "MID"
    if any(k in p for k in ("forward", "striker", "wing")):
        return "FWD"
    return "MID"


def possession_events(events: pd.DataFrame, match_id: int, possession: int,
                      cut_index: float | None = None,
                      team_only: bool = True) -> pd.DataFrame:
    """Sự kiện của 1 possession (sắp xếp theo thời gian), chỉ giữ ``index < cut_index``."""
    df = events[(events["match_id"] == match_id) & (events["possession"] == possession)]
    if team_only:
        df = df[df["team"] == df["possession_team"]]
    if cut_index is not None and not (isinstance(cut_index, float) and np.isnan(cut_index)):
        df = df[df["index"] < cut_index]
    return df.sort_values(["period", "timestamp", "index"])


def iter_possessions(events: pd.DataFrame, poss: pd.DataFrame):
    """Sinh (row_possession, DataFrame sự kiện) – nhanh hơn lọc lặp lại nhiều lần."""
    ev = events[events["team"] == events["possession_team"]]
    grouped = {k: g.sort_values(["period", "timestamp", "index"]) for k, g in ev.groupby(["match_id", "possession"])}
    for row in poss.itertuples(index=False):
        g = grouped.get((row.match_id, row.possession))
        if g is None:
            continue
        g = g[g["index"] < cut_bound(row)]
        yield row, g


def player_match_xg_xa(events: pd.DataFrame) -> pd.DataFrame:
    """xG, xA và xG+xA của mỗi cầu thủ trong mỗi trận.

    xA của một đường chuyền = xG của cú sút mà nó kiến tạo
    (StatsBomb cung cấp ``pass_assisted_shot_id``).
    """
    shots = events[events["type"] == "Shot"][["id", "match_id", "team", "player_id", "player", "shot_statsbomb_xg"]]
    xg = shots.groupby(["match_id", "team", "player_id", "player"])["shot_statsbomb_xg"].sum().rename("xg")

    assists = events[(events["type"] == "Pass") & events["pass_assisted_shot_id"].notna()]
    shot_xg = shots.set_index("id")["shot_statsbomb_xg"]
    assists = assists.assign(xa=assists["pass_assisted_shot_id"].map(shot_xg).fillna(0.0))
    xa = assists.groupby(["match_id", "team", "player_id", "player"])["xa"].sum().rename("xa")

    out = pd.concat([xg, xa], axis=1).fillna(0.0).reset_index()
    out["xg_xa"] = out["xg"] + out["xa"]
    return out


def player_match_minutes(events: pd.DataFrame) -> pd.DataFrame:
    """Ước lượng số phút thi đấu = (phút sự kiện cuối − phút sự kiện đầu) của cầu thủ."""
    e = events[events["player_id"].notna()]
    g = e.groupby(["match_id", "team", "player_id"])["minute"].agg(["min", "max"])
    g["minutes"] = (g["max"] - g["min"]).clip(lower=1)
    return g[["minutes"]].reset_index()


def player_roster(events: pd.DataFrame) -> pd.DataFrame:
    """Bảng (match_id, team, player_id, player, position_group) – vị trí phổ biến nhất."""
    e = events[events["player_id"].notna() & events["position"].notna()]
    pos = (e.groupby(["match_id", "team", "player_id", "player"])["position"]
             .agg(lambda s: s.mode().iloc[0]).reset_index())
    pos["position_group"] = pos["position"].map(position_group)
    return pos
