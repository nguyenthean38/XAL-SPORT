"""Hybrid Centrality (HC) – kết hợp centrality truyền thống với điểm XAI từ GNNExplainer.

Công thức (báo cáo 01/09, điều chỉnh 12/09 & 19/09):
  Bước 1  C_norm(p)   = centrality truyền thống, min-max trong (trận, đội)         [graphs/passing_network]
  Bước 2  XAI_raw(p)  = Σ_{s∈S_p} ŷ_s · Σ_{e∈E_p(s)} w_e ;  XAI_norm = min-max trong (trận, đội)
          với E_p(s) = các cạnh có p là người chuyền HOẶC người nhận trong possession s,
          w_e đã chuẩn hoá tổng = 1 trong mỗi possession, ŷ_s = xác suất GNN dự đoán s dẫn đến sút.
  Bước 3  HC_α(p)     = α·C_norm(p) + (1−α)·XAI_norm(p)
  Chọn α: grid search trên tập validation, tối đa hoá Spearman(HC, nhãn định lượng) trung bình theo (trận, đội).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from .graphs.passing_network import minmax

KEY = ["match_id", "team", "player_id"]


def xai_scores(edge_importance: pd.DataFrame) -> pd.DataFrame:
    """Bước 2: điểm XAI thô và chuẩn hoá cho từng (match_id, team, player_id).

    ``edge_importance`` cột: match_id, possession, team, src_player_id, dst_player_id, w_e, y_hat.
    Mỗi cạnh đóng góp ŷ_s·w_e cho CẢ người chuyền lẫn người nhận (nếu cùng một cầu thủ – self-loop – chỉ tính 1 lần).
    """
    df = edge_importance.copy()
    df["contrib"] = df["y_hat"].astype(float) * df["w_e"].astype(float)
    src = df[["match_id", "possession", "team", "src_player_id", "contrib"]].rename(columns={"src_player_id": "player_id"})
    dst = df[["match_id", "possession", "team", "dst_player_id", "contrib"]].rename(columns={"dst_player_id": "player_id"})
    self_loop = df["src_player_id"] == df["dst_player_id"]
    dst = dst[~self_loop.to_numpy()]
    both = pd.concat([src, dst], ignore_index=True)
    both["player_id"] = both["player_id"].astype("int64")
    out = both.groupby(KEY, sort=True).agg(xai_raw=("contrib", "sum"),
                                           n_possessions=("possession", "nunique")).reset_index()
    out["xai_norm"] = out.groupby(["match_id", "team"])["xai_raw"].transform(minmax)
    return out


def hybrid_centrality(c_norm: pd.Series | np.ndarray, xai_norm: pd.Series | np.ndarray, alpha: float) -> np.ndarray:
    """Bước 3: HC_α = α·C_norm + (1−α)·XAI_norm."""
    if not 0.0 <= alpha <= 1.0:
        raise ValueError("alpha phải trong [0, 1]")
    return alpha * np.asarray(c_norm, dtype=float) + (1.0 - alpha) * np.asarray(xai_norm, dtype=float)


def mean_spearman(df: pd.DataFrame, a: str, b: str, min_players: int = 5) -> tuple[float, float, int]:
    """Spearman(a, b) theo (trận, đội) rồi lấy trung bình. Trả (mean, std, n)."""
    rho = []
    for _, g in df.groupby(["match_id", "team"]):
        g = g[[a, b]].dropna()
        if len(g) >= min_players and g[a].std() > 0 and g[b].std() > 0:
            rho.append(spearmanr(g[a], g[b]).correlation)
    rho = np.asarray(rho, dtype=float)
    if len(rho) == 0:
        return float("nan"), float("nan"), 0
    return float(np.nanmean(rho)), float(np.nanstd(rho)), int(len(rho))


def alpha_search(df_val: pd.DataFrame, target: str = "xg_xa", step: float = 0.05,
                 c_col: str = "c_norm", x_col: str = "xai_norm") -> tuple[float, pd.DataFrame]:
    """Grid search α ∈ {0, step, …, 1} trên tập val; trả (α*, bảng alpha/rho_mean/rho_std/n).

    Hoàn toàn định lượng và tái lập (không phụ thuộc đánh giá chuyên gia). Khi hoà, chọn α nhỏ hơn
    gần 0.5 nhất (ưu tiên cân bằng hai thành phần) – quy tắc cố định để kết quả lặp lại được.
    """
    alphas = np.round(np.arange(0.0, 1.0 + 1e-9, step), 4)
    rows = []
    for a in alphas:
        d = df_val.assign(hc=hybrid_centrality(df_val[c_col], df_val[x_col], float(a)))
        m, s, n = mean_spearman(d, "hc", target)
        rows.append({"alpha": float(a), "rho_val_mean": m, "rho_val_std": s, "n_team_matches": n})
    table = pd.DataFrame(rows)
    best = table["rho_val_mean"].max()
    cands = table[np.isclose(table["rho_val_mean"], best)]["alpha"].to_numpy()
    alpha_star = float(cands[np.argmin(np.abs(cands - 0.5))])
    return alpha_star, table


def assemble(centrality: pd.DataFrame, xai: pd.DataFrame, minutes: pd.DataFrame | None,
             c_col: str = "pagerank_norm", min_minutes: float = 0.0) -> pd.DataFrame:
    """Ghép C_norm (bảng centrality_player_match) với XAI_norm; cầu thủ không có possession được giải
    thích nhận xai_raw = 0 (và được chuẩn hoá lại trong đội). Lọc theo số phút nếu có."""
    base = centrality[KEY + ["player", "position_group", "split", c_col, "xg_xa", "xt_contrib"]].copy()
    base = base.rename(columns={c_col: "c_norm"})
    base["player_id"] = base["player_id"].astype("int64")
    df = base.merge(xai[KEY + ["xai_raw", "n_possessions"]], on=KEY, how="left")
    df["xai_raw"] = df["xai_raw"].fillna(0.0)
    df["n_possessions"] = df["n_possessions"].fillna(0).astype(int)
    if minutes is not None:
        mins = minutes.copy()
        mins["player_id"] = mins["player_id"].astype("int64")
        df = df.merge(mins[KEY + ["minutes"]], on=KEY, how="left")
        df["minutes"] = df["minutes"].fillna(0.0)
        if min_minutes > 0:
            df = df[df["minutes"] >= min_minutes].reset_index(drop=True)
    # chuẩn hoá lại trong (trận, đội) sau khi lọc để cả hai thành phần cùng thang [0, 1]
    df["c_norm"] = df.groupby(["match_id", "team"])["c_norm"].transform(minmax)
    df["xai_norm"] = df.groupby(["match_id", "team"])["xai_raw"].transform(minmax)
    return df
