"""Bước 24: ba phép so còn thiếu, World Cup 2022, KHÔNG huấn luyện và không chạy lại GNN (dùng bảng v(S) đã lưu của bước 18, 22).

  A. Shapley đầy đủ so với Shapley GIỚI HẠN theo mạng chuyền bóng (ý tưởng của Cefis, Metulini & Carpita, 2026): cùng GNN, cùng pha bóng, cùng hàm
     giá trị; chỉ khác tập nhóm cầu thủ được xét. Đo: tổng các phần so với mức chênh dự đoán, Deletion / Insertion AUC, AOPC, bỏ 1 người, theo
     đúng hai cách bỏ và hai đích của bước 22. Không phải tái lập bài báo (khác dữ liệu, khác nhãn, khác đơn vị trò chơi).
     Kèm GStarX (Zhang, Liu, Shah & Sun, NeurIPS 2022): bài này cho rằng Shapley không phù hợp với đồ thị vì không xét cấu trúc, và thay bằng giá trị
     HN. Cài theo mục 4.1 và thuật toán 1, 2 của bài (n ≤ 11 nên tính chính xác); v(S) = xác suất lớp được dự đoán trên đồ thị con cảm sinh trừ kỳ
     vọng trên train Euro (phương trình 8). Thêm bản HN trên cách bỏ "thay trung bình" và Shapley tính trên cách "xoá hẳn" để so cùng điều kiện.
  B. Điểm cầu thủ theo trận của ba phương pháp chưa có trong bảng hồ sơ: GNNExplainer mặt nạ đỉnh, Integrated Gradients, Shapley giới hạn. Cùng các
     tiêu chí của bước 17 và 23: Spearman với xG + xA, Spearman với xGBuildup trong nhóm xG + xA = 0, độ ổn định hai nửa số trận, độ phân biệt,
     dự báo. Hiệu ghép cặp với Shapley.

Điểm GNNExplainer mặt nạ đỉnh của một cầu thủ trong một pha bóng = ŷ · mask_i / Σ mask (cùng cách bản quy từ cạnh: ŷ · trọng số chuẩn hoá tổng 1).

Dùng: python -X utf8 scripts/24_extra_comparators.py config_wc2022.yaml --source-config config.yaml
Đầu ra: outputs/wc2022/extra_comparators/
"""
import argparse
import importlib.util
import itertools
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xai_football.config import load_config, resolve  # noqa: E402
from xai_football.credit import KEY, paired_test, per_team_rho, split_half_stability, stability_difference  # noqa: E402
from xai_football.explain.benchmark import aopc, auc, removal_curves  # noqa: E402
from xai_football.explain.shapley import shapley_from_values  # noqa: E402
from xai_football.explain.restricted import connected_masks, hn_value, restricted_shapley  # noqa: E402


def load_step(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


S22, S23 = load_step("22_explainer_benchmark"), load_step("23_indicator_value")
PKEY = ["match_id", "possession"]
EXTRA = {"restricted": "Shapley giới hạn theo mạng chuyền", "ig": "Integrated Gradients", "gnnexplainer_n": "GNNExplainer mặt nạ đỉnh"}


A_METHODS = ["shapley", "restricted", "gstarx", "gstarx_mean", "shapley_remove"]


def part_a(out, odir, graphs, seed, n_boot, f0):
    bdir = out / "explainer_benchmark"
    sc = pd.read_parquet(bdir / "player_scores.parquet")
    by = {k: g.sort_values("node") for k, g in sc.groupby(PKEY, sort=False)}
    tabs = {"mean": S22.Tables(out / "full_test" / "v_tables_mean.npz"), "remove": S22.Tables(bdir / "v_tables_remove.npz")}
    rows, phi_rows, info, t0 = [], [], [], time.time()
    for g in graphs:
        k, n = S22.key_of(g), g.x.size(0)
        v = tabs["mean"][k]
        ok = connected_masks(n, g.edge_index.numpy())
        r = restricted_shapley(v, ok)
        full = by[k].shapley.to_numpy()
        delta = float(v[-1] - v[0])
        info.append({"match_id": k[0], "possession": k[1], "n": n, "share_admissible": float(ok.sum() / ((1 << n) - 1)), "delta": delta,
                     "sum_restricted": float(r.sum()), "sum_shapley": float(full.sum())})
        phi_rows.extend((k[0], k[1], int(p), float(x)) for p, x in zip(by[k].player_id, r))
        if n < 3:
            continue
        y_hat = float(v[-1])
        vr, ei = tabs["remove"][k], g.edge_index.numpy()
        cls0 = y_hat < 0.5                                              # lớp được dự đoán là "không sút"
        game = lambda u, zero: (1 - u) - (1 - f0) if zero else u - f0      # phương trình (8) của GStarX
        hn = {(m, z): hn_value(game(t, z), ei) for m, t in (("gstarx", vr), ("gstarx_mean", v)) for z in {False, cls0}}
        sr = shapley_from_values(vr)
        for mode, target in itertools.product(S22.MODES, S22.TARGETS):
            u = tabs[mode][k]
            flip = target == "pred" and y_hat < 0.5
            u = 1 - u if flip else u
            for m, s in (("shapley", -full if flip else full), ("restricted", -r if flip else r), ("gstarx", hn[("gstarx", flip)]),
                         ("gstarx_mean", hn[("gstarx_mean", flip)]), ("shapley_remove", -sr if flip else sr)):
                d = removal_curves(u, np.argsort(-s, kind="stable"))
                row = {"match_id": k[0], "unit": k[1], "mode": mode, "target": target, "method": m, "deletion_auc": auc(d["deletion"]),
                       "insertion_auc": auc(d["insertion"]), "aopc": aopc(d["deletion"])}
                row["drop1"] = float(u[-1] - d["deletion"][1])
                rows.append(row)
    df, inf = pd.DataFrame(rows), pd.DataFrame(info)
    pd.DataFrame(phi_rows, columns=[*PKEY, "player_id", "restricted"]).to_parquet(odir / "player_possession_restricted.parquet", index=False)
    inf.to_csv(odir / "restricted_per_graph.csv", index=False)
    res = pd.concat([S22.boot_means(df[(df["mode"] == m) & (df.target == t)], c, A_METHODS, n_boot, seed).assign(mode=m, target=t)
                     for m, t in itertools.product(S22.MODES, S22.TARGETS) for c in ("deletion_auc", "insertion_auc", "aopc", "drop1")], ignore_index=True)
    res.to_csv(odir / "restricted_benchmark.csv", index=False)
    df.to_parquet(odir / "comparators_per_graph.parquet", index=False)
    # cùng hàm giá trị: Shapley và HN đều tính trên "xoá hẳn" (cách của GStarX)
    same = pd.concat([S22.boot_means(df[(df["mode"] == m) & (df.target == t)], c, ["shapley_remove", "gstarx"], n_boot, seed, ref="shapley_remove").assign(mode=m, target=t)
                      for m, t in itertools.product(S22.MODES, S22.TARGETS) for c in ("deletion_auc", "insertion_auc")], ignore_index=True)
    same.to_csv(odir / "gstarx_same_value_function.csv", index=False)
    gap = (inf.sum_restricted - inf.delta).abs()
    summ = {"n_graphs": len(inf), "n_graphs_ge3": int((inf.n >= 3).sum()), "mean_share_admissible": float(inf.share_admissible.mean()),
            "sum_ratio_restricted": float(inf.sum_restricted.sum() / inf.delta.sum()), "sum_ratio_shapley": float(inf.sum_shapley.sum() / inf.delta.sum()),
            "max_gap_shapley": float((inf.sum_shapley - inf.delta).abs().max()), "mean_abs_gap_restricted": float(gap.mean()),
            "mean_abs_delta": float(inf.delta.abs().mean()), "share_exact_restricted": float((gap < 1e-9).mean()),
            "share_exact_restricted_ge3": float((gap[inf.n >= 3] < 1e-9).mean()), "seconds": time.time() - t0}
    # đối chiếu: số của Shapley đầy đủ phải trùng bước 22
    old = pd.read_csv(bdir / "benchmark.csv")
    old = old[(old.subset == S22_ALL) & (old.method == "shapley")].set_index(["mode", "target", "metric"])["mean"]
    new = res[res.method == "shapley"].set_index(["mode", "target", "metric"])["mean"]
    summ["max_diff_vs_step22"] = float(max(abs(new[i] - old[i]) for i in new.index))
    assert summ["max_diff_vs_step22"] < 1e-9 and summ["max_gap_shapley"] < 1e-9
    return res, summ


S22_ALL = "mọi pha bóng"


def part_b(out, odir, src_out, cfg, n_boot, n_boot_games):
    sdir = out / "shapley"
    sel = json.loads((src_out / "shapley" / "selection.json").read_text(encoding="utf-8"))["selected"]
    df = pd.read_csv(sdir / "player_match_all.csv").rename(columns={sel: "shap"})
    sc = pd.read_parquet(out / "explainer_benchmark" / "player_scores.parquet")
    yh = pd.read_parquet(sdir / "player_shapley_mean.parquet").drop_duplicates(PKEY)[[*PKEY, "y_hat"]]
    team = pd.read_parquet(sdir / "player_marginals.parquet")[[*PKEY, "team", "player_id"]]
    res = pd.read_parquet(odir / "player_possession_restricted.parquet")
    sc = sc.merge(yh, on=PKEY).merge(team, on=[*PKEY, "player_id"]).merge(res, on=[*PKEY, "player_id"])
    tot = sc.groupby(PKEY).gnnexplainer_n.transform("sum")
    sc["gnnexplainer_n"] = np.where(tot > 0, sc.y_hat * sc.gnnexplainer_n / tot.where(tot > 0, 1.0), 0.0)
    pm = sc.groupby(KEY)[list(EXTRA) + ["shapley"]].sum().reset_index()
    df = df.merge(pm, on=KEY, how="left").fillna({c: 0.0 for c in [*EXTRA, "shapley"]})
    assert float((df.shapley - df.shap).abs().max()) < 1e-9, "điểm Shapley theo trận không khớp bước 11"
    mt = pd.read_parquet(resolve(cfg, "data.raw_dir") / "matches.parquet")
    df["date"] = pd.to_datetime(df.match_id.map(mt.set_index("match_id").match_date))
    n_m = df.groupby("player_id").match_id.nunique()

    nf = df[df.xg_xa == 0]
    nf = nf[nf.groupby(["match_id", "team"])["player_id"].transform("size") >= 4]
    cols = ["shap", "xai_raw", *EXTRA]
    # bước 17 xếp hạng GNNExplainer theo cạnh bằng xai_norm; trong một đội min-max không đổi hạng nên Spearman theo đội trùng xai_raw
    R1 = {c: per_team_rho(df, c, "xg_xa") for c in cols}
    R2 = {c: per_team_rho(nf, c, "xgbuildup", min_players=4) for c in cols}
    stab = split_half_stability(df, cols, per90=True).set_index("column")

    # độ phân biệt và dự báo: đúng hàm của bước 23
    S23.ADDITIVE = [*cols, "xg_xa", "xgbuildup"]
    rng = np.random.default_rng(cfg["seed"])
    d = df[df.player_id.map(n_m) >= 3].reset_index(drop=True)
    X = S23.rates(d)
    games = d.groupby("team").match_id.unique()
    boots = np.full((n_boot_games, *X.shape), np.nan)
    for b in range(n_boot_games):
        cnt = {}
        for t, ms in games.items():
            for m in rng.choice(ms, len(ms), replace=True):
                cnt[(t, m)] = cnt.get((t, m), 0) + 1
        w = pd.Series([cnt.get(k, 0) for k in zip(d.team, d.match_id)], index=d.index, dtype=float)
        keep = w > 0
        boots[b] = S23.rates(d[keep], w[keep]).reindex(X.index)[X.columns].to_numpy()
    BV, Xa = np.nanvar(boots, axis=0, ddof=1), X.to_numpy()
    idx = rng.integers(0, len(X), (n_boot, len(X)))
    D = dict(zip(X.columns, 1 - BV.mean(0) / Xa.var(0, ddof=1)))
    Db = np.stack([1 - BV[i].mean(0) / Xa[i].var(0, ddof=1) for i in idx])
    cx = {c: j for j, c in enumerate(X.columns)}

    f = df[df.player_id.map(n_m) >= 4].sort_values(["player_id", "date", "match_id"]).reset_index(drop=True)
    f["k"] = f.groupby("player_id").cumcount()
    f["n"] = f.groupby("player_id").match_id.transform("size")
    past = S23.rates(f[f.k < f.n // 2])
    fut = S23.rates(f[f.k >= f.n // 2]).reindex(past.index)
    ip = rng.integers(0, len(past), (n_boot, len(past)))
    y = fut.xg_xa.to_numpy()
    P = past[cols].to_numpy()
    rho = {c: spearmanr(P[:, j], y).correlation for j, c in enumerate(cols)}
    rb = np.array([[spearmanr(P[i, j], y[i]).correlation for j in range(len(cols))] for i in ip])

    rows = []
    names = {"shap": "Shapley trên GNN", "xai_raw": "GNNExplainer quy từ cạnh", **EXTRA}
    for j, c in enumerate(cols):
        r = {"column": c, "name": names[c], "rho_xg_xa": float(R1[c].mean()), "n_team_matches": len(R1[c]), "rho_buildup_nf": float(R2[c].mean()),
             "n_team_matches_nf": len(R2[c]), "stability": float(stab.loc[c, "rho_split_half"]), "stability_ci_low": float(stab.loc[c, "ci_low"]),
             "stability_ci_high": float(stab.loc[c, "ci_high"]), "discrimination": D[c], "forecast_xg_xa": rho[c]}
        if c != "shap":
            t1, t2, sd = paired_test(R1["shap"], R1[c]), paired_test(R2["shap"], R2[c]), stability_difference(df, "shap", c)
            dd, fd = Db[:, cx["shap"]] - Db[:, cx[c]], rb[:, 0] - rb[:, j]
            r.update(d_xg_xa=t1["diff_mean"], d_xg_xa_ci_low=t1["ci_low"], d_xg_xa_ci_high=t1["ci_high"], d_xg_xa_p=t1["wilcoxon_p"],
                     d_buildup=t2["diff_mean"], d_buildup_ci_low=t2["ci_low"], d_buildup_ci_high=t2["ci_high"], d_buildup_p=t2["wilcoxon_p"],
                     d_stability=sd["diff"], d_stability_ci_low=sd["ci_low"], d_stability_ci_high=sd["ci_high"], d_stability_p=sd["p_boot"],
                     d_discrimination=D["shap"] - D[c], d_discrimination_ci_low=float(np.percentile(dd, 2.5)), d_discrimination_ci_high=float(np.percentile(dd, 97.5)),
                     d_forecast=rho["shap"] - rho[c], d_forecast_ci_low=float(np.percentile(fd, 2.5)), d_forecast_ci_high=float(np.percentile(fd, 97.5)))
        rows.append(r)
    t = pd.DataFrame(rows)
    t.to_csv(odir / "player_level.csv", index=False)
    # đối chiếu với các bước trước
    pf = pd.read_csv(sdir / "credit_profile.csv").set_index("column")
    ds = pd.read_csv(out / "indicator_value" / "discrimination.csv").set_index("column").discrimination
    fc = pd.read_csv(out / "indicator_value" / "forecast.csv").query("target == 'xG + xA'").set_index("column").rho
    q = t.set_index("column")
    chk = {"rho_xg_xa_shap": q.rho_xg_xa["shap"] - pf.rho_xg_xa[sel], "rho_xg_xa_gx_edge": q.rho_xg_xa["xai_raw"] - pf.rho_xg_xa["xai_norm"],
           "buildup_shap": q.rho_buildup_nf["shap"] - pf.rho_buildup_nf[sel], "stability_shap": q.stability["shap"] - pf.stability[sel],
           "stability_gx_edge": q.stability["xai_raw"] - pf.stability["xai_norm"], "discrimination_shap": q.discrimination["shap"] - ds["shap"],
           "discrimination_gx_edge": q.discrimination["xai_raw"] - ds["xai_raw"], "forecast_shap": q.forecast_xg_xa["shap"] - fc["shap"]}
    return t, {k: float(v) for k, v in chk.items()}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default="config_wc2022.yaml")
    ap.add_argument("--source-config", default="config.yaml")
    ap.add_argument("--n-boot", type=int, default=2000)
    ap.add_argument("--n-boot-games", type=int, default=500)
    a = ap.parse_args()
    cfg, src = load_config(a.config), load_config(a.source_config)
    out, src_out = resolve(cfg, "outputs_dir"), resolve(src, "outputs_dir")
    odir = out / "extra_comparators"
    odir.mkdir(parents=True, exist_ok=True)
    graphs = S22.load_graphs(resolve(cfg, "data.processed_dir"))
    gp = pd.read_csv(src_out / "gnn_predictions.csv")
    f0 = float(gp[(gp.model == "gat") & (gp.seed == 42) & (gp.split == "train")].y_hat.mean())      # kỳ vọng f⁰ trên train Euro
    res, summ = part_a(out, odir, graphs, cfg["seed"], a.n_boot, f0)
    summ["f0_train_euro"] = f0
    t, chk = part_b(out, odir, src_out, cfg, a.n_boot, a.n_boot_games)
    json.dump({"restricted": summ, "checks_vs_earlier_steps": chk, "n_boot": a.n_boot}, open(odir / "info.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps(summ, indent=1))
    print(res[["mode", "target", "metric", "method", "n", "mean", "diff_ref_minus", "diff_ci_low", "diff_ci_high", "share_ref_greater", "share_tie", "share_ref_less"]]
          .to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print(t.T.to_string(float_format=lambda x: f"{x:.3f}"))
    print("lệch so với các bước trước:", {k: f"{v:.1e}" for k, v in chk.items()})
