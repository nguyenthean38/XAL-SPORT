"""Baseline VAEP-lite – định giá hành động kiểu VAEP (Decroos et al., KDD 2019).

Giản lược so với bản gốc (socceraction):
* Chỉ mô hình hoá xác suất **sút trong ``horizon`` hành động kế tiếp của cùng đội**
  (bản gốc dùng ghi bàn / thủng lưới trong 10 hành động). ``horizon`` đếm mọi hành động
  trong trận (kể cả của đối phương); cú sút của đối phương KHÔNG tạo nhãn dương.
* Đặc trưng theo VAEP: loại hành động, toạ độ bắt đầu/kết thúc, khoảng cách & góc
  tới khung thành, kết quả, thời gian, cùng ngữ cảnh của ``n_prev`` hành động trước đó
  (NaN khi không có hành động trước trong cùng trận – HistGradientBoosting xử lý NaN).
* Mô hình: HistGradientBoostingClassifier (sklearn) thay cho CatBoost/XGBoost.
  Không cân bằng lớp để xác suất giữ được thang đo (V(a) là hiệu hai xác suất).

Giá trị hành động  V(a) = P(sút | sau a) − P(sút | trước a) (chỉ phần tấn công),
với P(sút | trước a) = P(sút | sau hành động liền trước của cùng đội trong cùng possession),
bằng 0 nếu a là hành động đầu tiên của possession.

Chống rò rỉ: ``fit`` chỉ nhận sự kiện các trận train; điểm possession chỉ dùng hành động
trước cú sút đầu tiên (``first_shot_index``).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

from ..data.possessions import cut_bound

ACTION_TYPES = ["Pass", "Carry", "Dribble", "Shot", "Ball Receipt*", "Ball Recovery",
                "Interception", "Clearance", "Miscontrol", "Dispossessed"]
_TYPE_IDX = {t: i for i, t in enumerate(ACTION_TYPES)}

# Đặc trưng của một hành động (bản thân nó). Các cột *_prev{k} lặp lại cho k hành động trước.
BASE_FEATURES = ["type_idx", "x", "y", "end_x", "end_y", "dx", "dy", "dist_goal", "angle_goal",
                 "end_dist_goal", "success", "under_pressure", "t", "period"]


def _action_frame(events: pd.DataFrame) -> pd.DataFrame:
    """Lọc các hành động có toạ độ và cầu thủ, sắp xếp theo thời gian, thêm cột dẫn xuất."""
    mask = events["type"].isin(ACTION_TYPES) & events["x"].notna() & events["player_id"].notna()
    ev = events.loc[mask].copy()
    ev = ev.sort_values(["match_id", "period", "timestamp", "index"]).reset_index(drop=True)
    ev["type_idx"] = ev["type"].map(_TYPE_IDX).astype(float)
    ev["end_x"] = ev["end_x"].fillna(ev["x"])
    ev["end_y"] = ev["end_y"].fillna(ev["y"])
    ev["success"] = np.where(ev["type"] == "Pass", (ev["pass_outcome"] == "Complete").astype(float), 1.0)
    ev["under_pressure"] = ev["under_pressure"].fillna(False).astype(float)
    ev["dx"] = ev["end_x"] - ev["x"]
    ev["dy"] = ev["end_y"] - ev["y"]
    # toạ độ chuẩn hoá [0,1]: quy về cùng tỉ lệ sân 120x80 khi tính khoảng cách tới khung thành
    ev["end_dist_goal"] = np.sqrt((ev["end_x"] - 1) ** 2 + ((ev["end_y"] - 0.5) * 80 / 120) ** 2)
    ev["t"] = (ev["minute"] * 60 + ev["second"]).astype(float)
    return ev


def _features(ev: pd.DataFrame, n_prev: int = 2) -> np.ndarray:
    """Ma trận đặc trưng [n, F]; NaN ở đặc trưng ngữ cảnh khi không có hành động trước cùng trận."""
    base = ev[BASE_FEATURES].astype(float)
    feats = [base.to_numpy()]
    match = ev["match_id"].to_numpy()
    team = ev["team"].to_numpy()
    t = ev["t"].to_numpy(dtype=float)
    n = len(ev)
    for k in range(1, n_prev + 1):
        prev = base.shift(k).to_numpy()
        same_match = np.zeros(n, dtype=bool)
        same_team = np.full(n, np.nan)
        dt = np.full(n, np.nan)
        if k < n:
            same_match[k:] = match[k:] == match[:-k]
            same_team[k:] = (team[k:] == team[:-k]).astype(float)
            dt[k:] = t[k:] - t[:-k]
        prev = np.where(same_match[:, None], prev, np.nan)
        same_team = np.where(same_match, same_team, np.nan)
        dt = np.where(same_match, dt, np.nan)
        feats.append(np.concatenate([prev, dt[:, None], same_team[:, None]], axis=1))
    return np.concatenate(feats, axis=1)


def _labels(ev: pd.DataFrame, horizon: int) -> np.ndarray:
    """y_i = 1 nếu trong cửa sổ [i, i+horizon] (cùng trận) có cú sút của **cùng đội** với hành động i.

    Vector hoá: trong mỗi nhóm (match, team) lấy vị trí (toàn cục) của cú sút kế tiếp bằng bfill,
    rồi so hiệu vị trí với ``horizon``. Vị trí toàn cục nên các hành động của đối phương xen giữa
    vẫn được đếm vào cửa sổ, đúng định nghĩa VAEP; cú sút của đối phương không tạo nhãn.
    Chính cú sút nhận nhãn 1 (hiệu vị trí = 0), như socceraction.
    ``ev`` phải đã được sắp xếp theo thời gian (như ``_action_frame``).
    """
    pos = pd.Series(np.arange(len(ev), dtype=float), index=ev.index)
    shot_pos = pos.where((ev["type"] == "Shot").to_numpy())
    next_shot = shot_pos.groupby([ev["match_id"], ev["team"]]).bfill()
    return ((next_shot - pos) <= horizon).fillna(False).to_numpy().astype(int)


class VaepLite:
    def __init__(self, horizon: int = 10, seed: int = 42, n_prev: int = 2):
        self.horizon = horizon
        self.n_prev = n_prev
        self.model = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_depth=6,
                                                    min_samples_leaf=50, l2_regularization=1.0,
                                                    early_stopping=True, validation_fraction=0.1,
                                                    n_iter_no_change=20, random_state=seed)

    # ----- huấn luyện -----
    def fit(self, events_train: pd.DataFrame) -> "VaepLite":
        """``events_train`` phải chỉ gồm sự kiện các trận train."""
        ev = _action_frame(events_train)
        X, y = _features(ev, self.n_prev), _labels(ev, self.horizon)
        self.model.fit(X, y)
        self.n_train_, self.pos_rate_train_ = len(y), float(y.mean())
        return self

    # ----- ứng dụng -----
    def action_values(self, events: pd.DataFrame) -> pd.DataFrame:
        """Bảng hành động với ``p_shot`` = P(sút | sau hành động) và ``vaep_value`` = V(a)."""
        ev = _action_frame(events)
        ev["p_shot"] = self.model.predict_proba(_features(ev, self.n_prev))[:, 1]
        # P(sút | trước a) = P(sút) sau hành động liền trước CỦA CÙNG ĐỘI trong cùng possession
        # (bỏ qua hành động phòng ngự xen giữa của đối phương); 0 nếu a mở đầu possession.
        prev_p = ev.groupby(["match_id", "possession", "team"], sort=False)["p_shot"].shift(1).fillna(0.0)
        ev["vaep_value"] = ev["p_shot"] - prev_p
        return ev

    @staticmethod
    def possession_scores_from_actions(av: pd.DataFrame, poss: pd.DataFrame) -> pd.DataFrame:
        """Điểm possession từ bảng ``action_values``: chỉ hành động của đội giữ bóng **trước cú sút đầu tiên**.

        * ``vaep_max`` = max P(sút) của các hành động (possession tới trạng thái nguy hiểm nhất ra sao).
        * ``vaep_sum`` = Σ V(a) của các hành động (tổng giá trị tạo ra trong possession).
        Possession không có hành động hợp lệ nhận 0.
        """
        av = av[av["team"] == av["possession_team"]]
        cut = poss[["match_id", "possession"]].copy()
        cut["_cut"] = [cut_bound(r) for r in poss.itertuples(index=False)]
        av = av.merge(cut, on=["match_id", "possession"], how="inner")
        av = av[av["index"] < av["_cut"]].drop(columns="_cut")
        agg = av.groupby(["match_id", "possession"]).agg(vaep_max=("p_shot", "max"),
                                                          vaep_sum=("vaep_value", "sum")).reset_index()
        out = poss[["match_id", "possession"]].merge(agg, on=["match_id", "possession"], how="left")
        return out.fillna({"vaep_max": 0.0, "vaep_sum": 0.0})

    def possession_scores(self, events: pd.DataFrame, poss: pd.DataFrame) -> pd.DataFrame:
        return self.possession_scores_from_actions(self.action_values(events), poss)

    @staticmethod
    def player_contributions_from_actions(av: pd.DataFrame) -> pd.DataFrame:
        """Σ V(a) theo (trận, đội, cầu thủ); bỏ chính cú sút (chỉ tính đóng góp dẫn tới sút)."""
        av = av[av["type"] != "Shot"]
        out = av.groupby(["match_id", "team", "player_id"])["vaep_value"].sum().reset_index()
        return out.rename(columns={"vaep_value": "vaep_contrib"})

    def player_contributions(self, events: pd.DataFrame) -> pd.DataFrame:
        return self.player_contributions_from_actions(self.action_values(events))
