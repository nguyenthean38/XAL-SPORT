"""Baseline xT – Expected Threat (Singh, 2019).

Mô hình Markov trên lưới ``grid_x × grid_y``:
    xT(z) = s(z)·g(z) + m(z)·Σ_z' T(z→z')·xT(z')
với s = xác suất sút từ ô z, g = xác suất ghi bàn khi sút, m = xác suất di chuyển,
T = ma trận chuyển ô (pass + carry).  Chỉ cần event data.

Ứng dụng cho hai bài toán:
* Dự đoán possession → sút: điểm possession = max xT của các ô bóng đi qua
  (trước cú sút) → so AUC với GNN.
* Đóng góp cầu thủ: Σ ΔxT của các đường chuyền/carry thành công → so với HC.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


class ExpectedThreat:
    def __init__(self, grid_x: int = 12, grid_y: int = 8, n_iter: int = 50):
        self.grid_x, self.grid_y, self.n_iter = grid_x, grid_y, n_iter
        self.xt: np.ndarray | None = None

    # ----- lưới -----
    def zone(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        zx = np.clip((np.asarray(x) * self.grid_x).astype(int), 0, self.grid_x - 1)
        zy = np.clip((np.asarray(y) * self.grid_y).astype(int), 0, self.grid_y - 1)
        return zx * self.grid_y + zy

    @property
    def n_zones(self) -> int:
        return self.grid_x * self.grid_y

    # ----- huấn luyện -----
    def fit(self, events: pd.DataFrame) -> "ExpectedThreat":
        """``events`` nên chỉ gồm các trận train để tránh rò rỉ."""
        ev = events[events["x"].notna()]
        moves = ev[ev["type"].isin(["Pass", "Carry"]) & ev["end_x"].notna()]
        ok = (moves["type"] == "Carry") | (moves["pass_outcome"] == "Complete")
        shots = ev[ev["type"] == "Shot"]

        Z = self.n_zones
        z_start = self.zone(ev["x"], ev["y"])
        counts = np.bincount(z_start[ev["type"].isin(["Pass", "Carry", "Shot"]).to_numpy()], minlength=Z).astype(float)
        shot_c = np.bincount(self.zone(shots["x"], shots["y"]), minlength=Z).astype(float)
        goal_c = np.bincount(self.zone(shots.loc[shots["shot_outcome"] == "Goal", "x"],
                                       shots.loc[shots["shot_outcome"] == "Goal", "y"]), minlength=Z).astype(float)
        move_c = np.bincount(self.zone(moves["x"], moves["y"]), minlength=Z).astype(float)

        # T(z→z') = số lần di chuyển THÀNH CÔNG từ z tới z' / TỔNG số lần di chuyển bắt đầu từ z
        # (kể cả thất bại) – phần thiếu hụt chính là xác suất mất bóng (giá trị 0), như Singh (2019).
        T = np.zeros((Z, Z))
        zs = self.zone(moves.loc[ok, "x"], moves.loc[ok, "y"])
        ze = self.zone(moves.loc[ok, "end_x"], moves.loc[ok, "end_y"])
        np.add.at(T, (zs, ze), 1.0)
        row = move_c[:, None]
        T = np.divide(T, row, out=np.zeros_like(T), where=row > 0)

        with np.errstate(divide="ignore", invalid="ignore"):
            s = np.nan_to_num(shot_c / counts)
            g = np.nan_to_num(goal_c / shot_c)
            m = np.nan_to_num(move_c / counts)
        xt = np.zeros(Z)
        for _ in range(self.n_iter):
            xt = s * g + m * (T @ xt)
        self.xt = xt
        self.s_, self.g_, self.m_, self.T_ = s, g, m, T
        return self

    # ----- ứng dụng -----
    def value(self, x, y) -> np.ndarray:
        assert self.xt is not None, "gọi fit() trước"
        return self.xt[self.zone(x, y)]

    def action_delta(self, events: pd.DataFrame) -> pd.Series:
        """ΔxT cho Pass thành công / Carry; 0 cho hành động khác."""
        ev = events
        ok = ((ev["type"] == "Carry") | ((ev["type"] == "Pass") & (ev["pass_outcome"] == "Complete"))) \
            & ev["x"].notna() & ev["end_x"].notna()
        delta = pd.Series(0.0, index=ev.index)
        delta[ok] = self.value(ev.loc[ok, "end_x"], ev.loc[ok, "end_y"]) - self.value(ev.loc[ok, "x"], ev.loc[ok, "y"])
        return delta

    def possession_scores(self, events: pd.DataFrame, poss: pd.DataFrame) -> pd.DataFrame:
        """Điểm xT cho possession = max xT của các vị trí (start/end) trước cú sút."""
        from ..data.possessions import iter_possessions

        rows = []
        for row, g in iter_possessions(events, poss):
            g = g[g["x"].notna()]
            if len(g) == 0:
                rows.append((row.match_id, row.possession, 0.0, 0.0))
                continue
            v = self.value(g["x"], g["y"])
            ends = g[g["end_x"].notna()]
            if len(ends):
                v = np.concatenate([v, self.value(ends["end_x"], ends["end_y"])])
            rows.append((row.match_id, row.possession, float(v.max()), float(v[-1])))
        return pd.DataFrame(rows, columns=["match_id", "possession", "xt_max", "xt_last"])

    def player_contributions(self, events: pd.DataFrame) -> pd.DataFrame:
        ev = events[events["player_id"].notna()].copy()
        ev["xt_delta"] = self.action_delta(ev)
        out = ev.groupby(["match_id", "team", "player_id"])["xt_delta"].sum().reset_index()
        return out.rename(columns={"xt_delta": "xt_contrib"})
