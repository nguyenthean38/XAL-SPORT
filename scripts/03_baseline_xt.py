"""Bước 3: baseline xT (Expected Threat).

Huấn luyện lưới xT trên các trận train, rồi:
  * điểm xT cho từng possession (so sánh với nhãn → AUC),
  * điểm xT cộng dồn cho từng cầu thủ/trận (cơ sở đối sánh với Hybrid Centrality sau này).
Kết quả lưu vào outputs/xt_*.csv và outputs/xt_grid.png.
"""
import json
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.baselines.xt import ExpectedThreat  # noqa: E402
from xai_football.config import load_config, resolve  # noqa: E402
from xai_football.data.possessions import player_match_xg_xa  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")


def plot_grid(xt: ExpectedThreat, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    grid = xt.xt.reshape(xt.grid_x, xt.grid_y).T  # hàng = y, cột = x
    fig, ax = plt.subplots(figsize=(9, 5))
    im = ax.imshow(grid, origin="lower", cmap="Reds", extent=[0, 120, 0, 80], aspect="equal")
    for i in range(xt.grid_x):
        for j in range(xt.grid_y):
            ax.text((i + 0.5) * 120 / xt.grid_x, (j + 0.5) * 80 / xt.grid_y, f"{grid[j, i]:.3f}",
                    ha="center", va="center", fontsize=6)
    ax.set_title("Lưới Expected Threat (xT) – huấn luyện trên tập train, hướng tấn công →")
    ax.set_xlabel("x (StatsBomb units)")
    ax.set_ylabel("y")
    fig.colorbar(im, ax=ax, fraction=0.03)
    fig.tight_layout()
    fig.savefig(path, dpi=150)


if __name__ == "__main__":
    cfg = load_config(sys.argv[1] if len(sys.argv) > 1 else None)
    proc, out = resolve(cfg, "data.processed_dir"), resolve(cfg, "outputs_dir")
    events = pd.read_parquet(proc / "events.parquet")
    poss = pd.read_parquet(proc / "possessions.parquet")
    split = json.load(open(proc / "split.json", encoding="utf-8"))

    xt = ExpectedThreat(cfg["xt"]["grid_x"], cfg["xt"]["grid_y"], cfg["xt"]["n_iter"])
    xt.fit(events[events["match_id"].isin(split["train"])])
    np.save(out / "xt_grid.npy", xt.xt)
    plot_grid(xt, out / "xt_grid.png")

    # --- Bài toán dự đoán: possession → sút ---
    scores = xt.possession_scores(events, poss).merge(poss[["match_id", "possession", "y", "split"]],
                                                      on=["match_id", "possession"])
    scores.to_csv(out / "xt_possession_scores.csv", index=False)
    rows = []
    for name in ("train", "val", "test"):
        s = scores[scores["split"] == name]
        rows.append({"split": name, "n": len(s), "pos_rate": s["y"].mean(),
                     "auc_roc_xt_max": roc_auc_score(s["y"], s["xt_max"]),
                     "auc_pr_xt_max": average_precision_score(s["y"], s["xt_max"]),
                     "auc_roc_xt_last": roc_auc_score(s["y"], s["xt_last"])})
    metrics = pd.DataFrame(rows)
    metrics.to_csv(out / "xt_prediction_metrics.csv", index=False)
    print("\n=== xT – bài toán dự đoán possession → sút ===")
    print(metrics.to_string(index=False, float_format=lambda v: f"{v:.4f}"))

    # --- Đóng góp cầu thủ theo trận + đối chiếu với xG+xA ---
    contrib = xt.player_contributions(events)
    names = events[events["player_id"].notna()].groupby("player_id")["player"].first()
    contrib["player"] = contrib["player_id"].map(names)
    gt = player_match_xg_xa(events)[["match_id", "team", "player_id", "xg", "xa", "xg_xa"]]
    contrib = contrib.merge(gt, on=["match_id", "team", "player_id"], how="left").fillna({"xg": 0, "xa": 0, "xg_xa": 0})
    contrib.to_csv(out / "xt_player_match.csv", index=False)

    from scipy.stats import spearmanr
    rho = []
    for (_, _), g in contrib.groupby(["match_id", "team"]):
        if len(g) >= 5 and g["xg_xa"].std() > 0:
            rho.append(spearmanr(g["xt_contrib"], g["xg_xa"]).correlation)
    print(f"\nSpearman(xT đóng góp, xG+xA) trung bình theo (trận, đội): {np.nanmean(rho):.3f} "
          f"(n={len(rho)} đội-trận)")

    season = contrib.groupby(["player_id", "player"]).agg(matches=("match_id", "nunique"),
                                                          xt_total=("xt_contrib", "sum"),
                                                          xg_xa_total=("xg_xa", "sum")).reset_index()
    season["xt_per_match"] = season["xt_total"] / season["matches"]
    season = season.sort_values("xt_total", ascending=False)
    season.to_csv(out / "xt_player_season.csv", index=False)
    print("\nTop 10 cầu thủ theo tổng xT cả giải:")
    print(season.head(10).to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(f"\nKết quả lưu tại {out}")
