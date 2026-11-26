"""Bước 16: điểm Shapley có phụ thuộc vào lần huấn luyện cụ thể không?

Bước 11 tính Shapley trên GAT seed 42. Bước 07 đã lưu thêm GAT seed 43 và 44 (cùng dữ liệu, cùng siêu tham số, chỉ khác
khởi tạo). Bước này tính lại Shapley (hàm giá trị đã chọn trên val ở bước 12) trên hai mô hình đó – KHÔNG huấn luyện
gì – rồi đo mức đồng thuận giữa ba lần:
  * trong từng possession: Spearman giữa φ của hai seed, và hai seed có chọn cùng cầu thủ quan trọng nhất không;
  * theo (trận, đội): Spearman giữa điểm cầu thủ-trận của hai seed;
  * cả giải: Spearman giữa điểm / 90 phút của cầu thủ ≥ 3 trận.
và lặp lại hai phép đo chính (Spearman với xG + xA, độ ổn định hai nửa) cho từng seed và cho trung bình ba seed.

Dùng: python -X utf8 scripts/16_seed_robustness.py [config.yaml] [--source-config config.yaml] [--seeds 42 43 44]
Đầu ra (outputs/shapley/): seed_robustness.csv, seed_agreement.csv, player_shapley_{mode}_seed{S}.parquet
"""
import argparse
import json
import logging
import sys
import time
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve, set_seed  # noqa: E402
from xai_football.credit import KEY, split_half_stability  # noqa: E402
from xai_football.explain.shapley import graph_rows, player_match_scores, rows_to_frame, shapley_graph  # noqa: E402
from xai_football.hybrid import mean_spearman  # noqa: E402
from xai_football.models.gnn import load_model  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("seeds")
TARGET = "xg_xa"


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default=None)
    ap.add_argument("--source-config", default=None)
    ap.add_argument("--arch", default="gat", choices=["gat", "gcn"])
    ap.add_argument("--seeds", nargs="+", type=int, default=[42, 43, 44])
    ap.add_argument("--only-seed", type=int, default=None, help="chỉ tính và lưu Shapley của một seed rồi thoát (chạy dài)")
    return ap.parse_args()


def load_graphs(proc: Path) -> list:
    out = []
    for s in ("train", "val", "test"):
        p = proc / "graphs" / f"{s}.pt"
        if p.exists():
            gs = torch.load(p, weights_only=False)
            for g in gs:
                g.split = s
            out.extend(gs)
    return out


if __name__ == "__main__":
    args = parse_args()
    cfg = load_config(args.config)
    external = args.source_config is not None
    src_cfg = load_config(args.source_config) if external else cfg
    set_seed(cfg["seed"])
    torch.set_grad_enabled(False)
    proc, out = resolve(cfg, "data.processed_dir"), resolve(cfg, "outputs_dir")
    src_out = resolve(src_cfg, "outputs_dir")
    sdir = out / "shapley"
    sel = json.loads((src_out / "shapley" / "selection.json").read_text(encoding="utf-8"))["selected"]
    mode = "mean" if sel.startswith("shap_mean") else "remove"
    main_seed = json.loads((sdir / "run_info.json").read_text(encoding="utf-8"))["seed"]

    # ---------------- Shapley theo possession cho từng seed ----------------
    graphs = None
    per_seed = {}
    for seed in ([args.only_seed] if args.only_seed else args.seeds):
        path = sdir / (f"player_shapley_{mode}.parquet" if seed == main_seed else f"player_shapley_{mode}_seed{seed}.parquet")
        if path.exists():
            per_seed[seed] = pd.read_parquet(path)
            continue
        graphs = graphs or load_graphs(proc)
        model, norm, _ = load_model(src_out / "models" / f"{args.arch}_seed{seed}.pt")
        rows, gap, t0 = [], 0.0, time.time()
        for g in graphs:
            res = shapley_graph(model, norm, g, mode=mode)
            rows.extend(graph_rows(g, res))
            gap = max(gap, res["gap"])
        assert gap < 1e-5, f"seed {seed}: vi phạm tính hiệu quả {gap:.2e}"
        per_seed[seed] = rows_to_frame(rows)
        per_seed[seed].to_parquet(path, index=False)
        log.info("seed %d: %d đồ thị, %.0f s, sai lệch hiệu quả lớn nhất %.1e", seed, len(graphs), time.time() - t0, gap)
    if args.only_seed:
        sys.exit(0)

    # ---------------- điểm cầu thủ theo trận của từng seed, trên khung của bước 12 ----------------
    df = pd.read_csv(sdir / "player_match_all.csv")
    df["player_id"] = df["player_id"].astype("int64")
    cols = []
    for seed, d in per_seed.items():
        c = f"shap_seed{seed}"
        df = df.merge(player_match_scores(d, name=c).rename(columns={f"{c}_raw": c}).drop(columns=f"{c}_n_poss"), on=KEY, how="left")
        df[c] = df[c].fillna(0.0)
        cols.append(c)
    df["shap_seed_mean"] = df[cols].mean(axis=1)
    assert np.allclose(df[f"shap_seed{main_seed}"], df[sel], atol=1e-9), "điểm seed chính không khớp bước 11"
    eval_df = df if external else df[df.split == "test"]
    eval_name = "mọi trận (giải ngoài)" if external else "test"

    # AUC của từng mô hình trên chính các possession này (đọc từ ŷ đã tính)
    from sklearn.metrics import average_precision_score, roc_auc_score
    stab = split_half_stability(df, cols + ["shap_seed_mean"]).set_index("column")
    rows = []
    for c in cols + ["shap_seed_mean"]:
        m, s, n = mean_spearman(eval_df, c, TARGET)
        row = {"score": c, "subset": eval_name, "rho_xg_xa": m, "rho_std": s, "n_team_matches": n,
               "stability": float(stab.loc[c, "rho_split_half"]), "stability_ci_low": float(stab.loc[c, "ci_low"]),
               "stability_ci_high": float(stab.loc[c, "ci_high"])}
        if c != "shap_seed_mean":
            d = per_seed[int(c.replace("shap_seed", ""))].drop_duplicates(["match_id", "possession"])
            d = d if external else d[d.split == "test"]
            row.update(auc_roc=float(roc_auc_score(d.y, d.y_hat)), auc_pr=float(average_precision_score(d.y, d.y_hat)),
                       mean_v_empty=float(d.v_empty.mean()))
        rows.append(row)
    rob = pd.DataFrame(rows)
    rob.to_csv(sdir / "seed_robustness.csv", index=False)

    # ---------------- đồng thuận giữa từng cặp seed ----------------
    season = df.groupby("player_id").agg(matches=("match_id", "nunique"), minutes=("minutes", "sum"),
                                         **{c: (c, "sum") for c in cols}).reset_index()
    season = season[season.matches >= 3]
    agree = []
    for a, b in combinations(per_seed, 2):
        ca, cb = f"shap_seed{a}", f"shap_seed{b}"
        m = per_seed[a].merge(per_seed[b], on=["match_id", "possession", "player_id"], suffixes=("_a", "_b"))
        m = m if external else m[m.split_a == "test"]
        m = m[m.n_players_a >= 3]
        rho_p, top1 = [], []
        for _, g in m.groupby(["match_id", "possession"]):
            if g.phi_a.std() > 0 and g.phi_b.std() > 0:
                rho_p.append(spearmanr(g.phi_a, g.phi_b).correlation)
            top1.append(g.player_id.iloc[int(np.argmax(g.phi_a.to_numpy()))] == g.player_id.iloc[int(np.argmax(g.phi_b.to_numpy()))])
        rho_tm, _, n_tm = mean_spearman(eval_df, ca, cb)
        agree.append({"seed_a": a, "seed_b": b, "subset": eval_name,
                      "possession_spearman_mean": float(np.mean(rho_p)), "possession_top1_agreement": float(np.mean(top1)),
                      "n_possessions": len(top1), "possession_yhat_pearson":
                          float(np.corrcoef(*(m.drop_duplicates(["match_id", "possession"])[["y_hat_a", "y_hat_b"]].to_numpy().T))[0, 1]),
                      "team_match_spearman_mean": rho_tm, "n_team_matches": n_tm,
                      "player_match_spearman_pooled": float(spearmanr(eval_df[ca], eval_df[cb]).correlation),
                      "season_p90_spearman": float(spearmanr(season[ca] / season.minutes, season[cb] / season.minutes).correlation),
                      "n_players_season": len(season)})
    agree = pd.DataFrame(agree)
    agree.to_csv(sdir / "seed_agreement.csv", index=False)

    print(f"\n=== Shapley ({mode}) trên các mô hình GAT khác seed – {eval_name} ===")
    print(rob.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print("\n=== Đồng thuận giữa từng cặp seed ===")
    print(agree.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(f"\nKết quả lưu tại {sdir}")
