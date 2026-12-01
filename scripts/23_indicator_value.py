"""Bước 23: điểm cầu thủ có mang thông tin MỚI và CÓ ÍCH không (so với các chỉ số đã có), trên World Cup 2022.

Trả lời hai câu: "đề xuất tiêu chí mới thì nó có lợi ích gì, vì sao phải dùng thêm" và "nếu nói tiêu chí đó quan trọng thì chứng minh
bằng cách nào". Không huấn luyện gì; chỉ đọc các bảng điểm đã có của bước 12, 14, 15.

  A. Độ phân biệt (Franks et al., 2016, phương trình 2): D = 1 − E_p[V̂ar(X_p)] / Var_p(X_p), phương sai lấy mẫu V̂ar(X_p) ước lượng
     bằng bootstrap các TRẬN của từng đội (mục 3 của bài). D gần 1: chênh lệch giữa các cầu thủ lớn hơn nhiều so với dao động may rủi.
  B. Tính độc lập (phương trình 8): I = Var[Z_m | Z_M] / Var[Z_m] = C_mm − C_mM C_MM⁻¹ C_Mm. I gần 0: chỉ số suy ra được từ các chỉ
     số M đã có; I gần 1: thông tin mới. Khác bài gốc: ma trận tương quan C ước lượng bằng điểm chuẩn theo hạng (normal scores, hạng
     trung bình khi bằng nhau) thay cho rank-likelihood của gói R sbgcop.
  C. Dự báo: điểm ở nửa đầu số trận (theo NGÀY thi đấu) so với thành tích ở nửa sau, cầu thủ ≥ 4 trận. Căn cứ: Franks et al. mục 2.2
     (chỉ số ổn định thì kỳ này dự báo được kỳ sau), Davis et al. (2024) mục 5.1 và 5.3 (dùng chỉ số để dự báo). Hai thành tích đích:
     xG + xA và xGBuildup, mỗi 90 phút. Thêm bản "bổ sung": tương quan riêng phần theo hạng khi đã biết xG + xA nửa đầu; và bản đã
     khử vị trí thi đấu.
  Khoảng tin cậy 95%: bootstrap theo cầu thủ; riêng C có thêm bootstrap theo ĐỘI (thận trọng hơn vì đồng đội không độc lập).

Dùng: python -X utf8 scripts/23_indicator_value.py config_wc2022.yaml --source-config config.yaml
Đầu ra: outputs/wc2022/indicator_value/
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm, rankdata, spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve  # noqa: E402
from xai_football.credit import KEY  # noqa: E402

NAMES = {"shap": "Shapley trên GNN", "xai_raw": "GNNExplainer", "solo": "Một mình", "leave_one_out": "Bỏ-một-người",
         "vshap_state": "TreeSHAP trên VAEP-lite", "vaep_contrib": "VAEP-lite", "xt_contrib": "xT", "xgchain": "xGChain",
         "xgbuildup": "xGBuildup", "c_norm": "PageRank", "xg_xa": "xG + xA"}
ADDITIVE = [c for c in NAMES if c != "c_norm"]             # điểm cộng dồn: quy về 90 phút; PageRank: lấy trung bình
EXISTING = ["xg_xa", "xgchain", "xgbuildup", "xt_contrib", "vaep_contrib"]


def rates(df: pd.DataFrame, weight: pd.Series | None = None) -> pd.DataFrame:
    """Điểm mỗi 90 phút (điểm cộng dồn) hoặc trung bình (PageRank) của từng cầu thủ. ``weight``: số lần mỗi dòng được lấy."""
    w = pd.Series(1.0, index=df.index) if weight is None else weight
    g = df.player_id
    out = {}
    mins = (df.minutes * w).groupby(g).sum()
    for c in ADDITIVE:
        out[c] = (df[c] * w).groupby(g).sum() * 90.0 / mins
    out["c_norm"] = (df.c_norm * w).groupby(g).sum() / w.groupby(g).sum()
    return pd.DataFrame(out)


def nscore(x: np.ndarray) -> np.ndarray:
    return norm.ppf(rankdata(x) / (len(x) + 1))


def independence(X: pd.DataFrame, m: str, M: list[str]) -> float:
    Z = np.column_stack([nscore(X[c].to_numpy()) for c in [m, *M]])
    C = np.corrcoef(Z, rowvar=False)
    return float(C[0, 0] - C[0, 1:] @ np.linalg.solve(C[1:, 1:], C[1:, 0]))


def partial_spearman(x, y, Z) -> float:
    """Spearman riêng phần: tương quan giữa phần dư của hạng x và hạng y sau hồi quy tuyến tính theo các cột của Z (đã là hạng / 0-1)."""
    A = np.column_stack([np.ones(len(x)), Z])
    r = lambda v: (lambda h: h - A @ np.linalg.lstsq(A, h, rcond=None)[0])(rankdata(v))
    return float(np.corrcoef(r(x), r(y))[0, 1])


def ci(a):
    a = np.asarray(a, dtype=float)
    return float(np.nanpercentile(a, 2.5)), float(np.nanpercentile(a, 97.5))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default="config_wc2022.yaml")
    ap.add_argument("--source-config", default="config.yaml")
    ap.add_argument("--n-boot", type=int, default=2000)
    ap.add_argument("--n-boot-games", type=int, default=500)
    args = ap.parse_args()
    cfg, src = load_config(args.config), load_config(args.source_config)
    out, sdir = resolve(cfg, "outputs_dir"), resolve(cfg, "outputs_dir") / "shapley"
    odir = out / "indicator_value"
    odir.mkdir(parents=True, exist_ok=True)
    sel = json.loads((resolve(src, "outputs_dir") / "shapley" / "selection.json").read_text(encoding="utf-8"))["selected"]
    rng = np.random.default_rng(cfg["seed"])

    df = pd.read_csv(sdir / "player_match_all.csv").rename(columns={sel: "shap"})
    v = pd.read_csv(sdir / "vaep_shap_player_match.csv")[KEY + ["vshap_state"]]
    pm = pd.read_parquet(sdir / "player_marginals.parquet").groupby(KEY)[["leave_one_out", "solo"]].sum().reset_index()
    df = df.merge(v, on=KEY, how="left").merge(pm, on=KEY, how="left").fillna({"leave_one_out": 0.0, "solo": 0.0, "vshap_state": 0.0})
    mt = pd.read_parquet(resolve(cfg, "data.raw_dir") / "matches.parquet")
    df["date"] = pd.to_datetime(df.match_id.map(mt.set_index("match_id").match_date))
    assert df.date.notna().all() and df[list(NAMES)].notna().all().all()
    n_m = df.groupby("player_id").match_id.nunique()

    # ------------------------------------------------ A. độ phân biệt ------------------------------------------------
    d = df[df.player_id.map(n_m) >= 3].reset_index(drop=True)
    X = rates(d)
    games = d.groupby("team").match_id.unique()
    boots = np.full((args.n_boot_games, *X.shape), np.nan)
    for b in range(args.n_boot_games):
        cnt = {}
        for team, ms in games.items():
            for m in rng.choice(ms, len(ms), replace=True):
                cnt[(team, m)] = cnt.get((team, m), 0) + 1
        w = pd.Series([cnt.get(k, 0) for k in zip(d.team, d.match_id)], index=d.index, dtype=float)
        keep = w > 0
        boots[b] = rates(d[keep], w[keep]).reindex(X.index)[X.columns].to_numpy()
    BV = np.nanvar(boots, axis=0, ddof=1)
    Xa = X.to_numpy()
    idx = rng.integers(0, len(X), (args.n_boot, len(X)))
    D = 1 - BV.mean(0) / Xa.var(0, ddof=1)
    Db = np.stack([1 - BV[i].mean(0) / Xa[i].var(0, ddof=1) for i in idx])
    j0 = list(X.columns).index("shap")
    rows = []
    for j, c in enumerate(X.columns):
        lo, hi = ci(Db[:, j])
        dl, dh = ci(Db[:, j0] - Db[:, j])
        rows.append({"column": c, "name": NAMES[c], "discrimination": D[j], "ci_low": lo, "ci_high": hi,
                     "shap_minus": D[j0] - D[j], "diff_ci_low": dl, "diff_ci_high": dh, "n_players": len(X)})
    disc = pd.DataFrame(rows).sort_values("discrimination", ascending=False)
    disc.to_csv(odir / "discrimination.csv", index=False)

    # ------------------------------------------------ B. tính độc lập ------------------------------------------------
    SETS = {"xG + xA": ["xg_xa"], "năm chỉ số đã có": EXISTING}
    rows = []
    for m in ("shap", "xai_raw", "solo", "leave_one_out", "vshap_state", "c_norm", "xgchain", "xgbuildup", "xt_contrib", "vaep_contrib"):
        for sname, M in SETS.items():
            M = [c for c in M if c != m]
            b = [independence(X.iloc[i], m, M) for i in idx[:1000]]
            lo, hi = ci(b)
            rows.append({"column": m, "name": NAMES[m], "given": sname, "n_given": len(M), "independence": independence(X, m, M),
                         "ci_low": lo, "ci_high": hi, "n_players": len(X)})
    ind = pd.DataFrame(rows)
    ind.to_csv(odir / "independence.csv", index=False)

    # ------------------------------------------------ C. dự báo ------------------------------------------------
    d = df[df.player_id.map(n_m) >= 4].sort_values(["player_id", "date", "match_id"]).reset_index(drop=True)
    d["k"] = d.groupby("player_id").cumcount()
    d["n"] = d.groupby("player_id").match_id.transform("size")
    past, fut = rates(d[d.k < d.n // 2]), rates(d[d.k >= d.n // 2])
    fut = fut.reindex(past.index)
    info = d.drop_duplicates("player_id").set_index("player_id").reindex(past.index)
    pos = pd.get_dummies(info.position_group).to_numpy(float)[:, 1:]
    teams = info.team.to_numpy()
    uteams = np.unique(teams)
    where = {t: np.flatnonzero(teams == t) for t in uteams}
    N = len(past)
    idx_p = rng.integers(0, N, (args.n_boot, N))
    idx_t = [np.concatenate([where[t] for t in rng.choice(uteams, len(uteams), replace=True)]) for _ in range(args.n_boot)]
    rows = []
    for target in ("xg_xa", "xgbuildup"):
        y = fut[target].to_numpy()
        base = past["xg_xa"].to_numpy()

        def stats(c, i):
            x, yy = past[c].to_numpy()[i], y[i]
            return (spearmanr(x, yy).correlation, partial_spearman(x, yy, pos[i]),
                    np.nan if c == "xg_xa" else partial_spearman(x, yy, np.column_stack([rankdata(base[i]), pos[i]])))

        allidx = np.arange(N)
        S0 = {c: stats(c, allidx) for c in NAMES}
        Bp = {c: np.array([stats(c, i) for i in idx_p]) for c in NAMES}
        Bt = {c: np.array([stats(c, i) for i in idx_t]) for c in NAMES}
        for c in NAMES:
            r = {"target": NAMES[target], "column": c, "name": NAMES[c], "n_players": N, "n_teams": len(uteams)}
            for q, lab in enumerate(("rho", "rho_pos", "partial")):
                r[lab] = S0[c][q]
                r[f"{lab}_ci_low"], r[f"{lab}_ci_high"] = ci(Bp[c][:, q])
                r[f"{lab}_team_ci_low"], r[f"{lab}_team_ci_high"] = ci(Bt[c][:, q])
                if c != "shap":
                    r[f"d_{lab}"] = S0["shap"][q] - S0[c][q]
                    r[f"d_{lab}_ci_low"], r[f"d_{lab}_ci_high"] = ci(Bp["shap"][:, q] - Bp[c][:, q])
                    r[f"d_{lab}_team_ci_low"], r[f"d_{lab}_team_ci_high"] = ci(Bt["shap"][:, q] - Bt[c][:, q])
            rows.append(r)
    fc = pd.DataFrame(rows)
    fc.to_csv(odir / "forecast.csv", index=False)

    # nối tiêu chí với lợi ích: độ ổn định (bước 17) và khả năng dự báo, trên các cách chấm có cả hai
    pf = pd.read_csv(sdir / "credit_profile.csv")
    alias = {sel: "shap", "xai_norm": "xai_raw"}
    st = {alias.get(c, c): s for c, s in zip(pf.column, pf.stability)}
    link = fc[fc.column.isin(st)].assign(stability=lambda t: t.column.map(st))
    lk = {t: {"n_methods": int(len(g)), "spearman_stability_vs_forecast": float(spearmanr(g.stability, g.rho).correlation)}
          for t, g in link.groupby("target")}
    json.dump({"n_players_ge3": int(len(X)), "n_players_ge4": int(N), "n_teams_ge4": int(len(uteams)), "n_boot": args.n_boot,
               "n_boot_games": args.n_boot_games, "selected": sel, "link": lk,
               "matches_past_mean": float((d.n // 2).groupby(d.player_id).first().mean()),
               "matches_future_mean": float((d.n - d.n // 2).groupby(d.player_id).first().mean()),
               "share_fringe_past_group_stage": float((d[d.k < d.n // 2].match_id.map(mt.set_index("match_id").competition_stage) == "Group Stage").mean())},
              open(odir / "info.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    f = lambda x: f"{x:.3f}"
    print("=== A. Độ phân biệt ==="); print(disc.to_string(index=False, float_format=f))
    print("\n=== B. Tính độc lập ==="); print(ind.to_string(index=False, float_format=f))
    print("\n=== C. Dự báo ===")
    print(fc[["target", "column", "rho", "rho_ci_low", "rho_ci_high", "rho_pos", "partial", "partial_ci_low", "partial_ci_high", "partial_team_ci_low",
              "partial_team_ci_high", "d_rho", "d_rho_ci_low", "d_rho_ci_high", "d_rho_team_ci_low", "d_rho_team_ci_high"]].to_string(index=False, float_format=f))
    print(json.dumps(json.load(open(odir / "info.json", encoding="utf-8")), ensure_ascii=False))
