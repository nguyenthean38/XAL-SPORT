"""Bước 6: baseline VAEP-lite (định giá hành động kiểu VAEP, mô hình HistGradientBoosting).

Huấn luyện P(sút trong ``horizon`` hành động kế tiếp của cùng đội) trên sự kiện các trận train, rồi:
  * điểm VAEP cho từng possession (chỉ hành động trước cú sút đầu tiên) → AUC so với nhãn,
    thử hai cách gộp: ``vaep_max`` (max P(sút)) và ``vaep_sum`` (Σ V(a)); cột chính = cột có
    AUC-PR cao hơn trên val,
  * đóng góp Σ V(a) cho từng cầu thủ/trận → Spearman với xG+xA (đối sánh với Hybrid Centrality).
Kết quả lưu vào outputs/vaep_*.csv.
"""
import json
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import average_precision_score, roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.baselines.vaep_lite import VaepLite  # noqa: E402
from xai_football.config import load_config, resolve, set_seed  # noqa: E402
from xai_football.data.possessions import player_match_xg_xa  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("06_baseline_vaep")

SCORE_COLS = ("vaep_max", "vaep_sum")


def _metrics(scores: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for name in ("train", "val", "test"):
        s = scores[scores["split"] == name]
        row = {"split": name, "n": len(s), "pos_rate": s["y"].mean()}
        for c in SCORE_COLS:
            row[f"auc_roc_{c}"] = roc_auc_score(s["y"], s[c])
            row[f"auc_pr_{c}"] = average_precision_score(s["y"], s[c])
        rows.append(row)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    t0 = time.time()
    cfg = load_config(sys.argv[1] if len(sys.argv) > 1 else None)
    set_seed(cfg["seed"])
    proc, out = resolve(cfg, "data.processed_dir"), resolve(cfg, "outputs_dir")
    events = pd.read_parquet(proc / "events.parquet")
    poss = pd.read_parquet(proc / "possessions.parquet")
    split = json.load(open(proc / "split.json", encoding="utf-8"))
    horizon = int(cfg["vaep_lite"]["horizon"])

    # --- Huấn luyện chỉ trên sự kiện các trận train ---
    model = VaepLite(horizon=horizon, seed=cfg["seed"])
    model.fit(events[events["match_id"].isin(split["train"])])
    log.info("Fit xong: %d hành động train, tỉ lệ nhãn dương %.4f, %d cây, %.1fs",
             model.n_train_, model.pos_rate_train_, model.model.n_iter_, time.time() - t0)

    # Tính giá trị hành động một lần cho toàn bộ sự kiện (mô hình đã cố định sau fit)
    av = model.action_values(events)
    assert not av["vaep_value"].isna().any(), "vaep_value chứa NaN"
    log.info("Định giá %d hành động (%.1fs)", len(av), time.time() - t0)

    # --- Bài toán dự đoán: possession → sút (chỉ hành động trước cú sút đầu tiên) ---
    scores = model.possession_scores_from_actions(av, poss).merge(
        poss[["match_id", "possession", "y", "split"]], on=["match_id", "possession"])
    metrics = _metrics(scores)
    val = metrics.set_index("split").loc["val"]
    primary = max(SCORE_COLS, key=lambda c: val[f"auc_pr_{c}"])
    metrics.insert(3, "score_col", primary)
    metrics.insert(4, "auc_roc", metrics[f"auc_roc_{primary}"])
    metrics.insert(5, "auc_pr", metrics[f"auc_pr_{primary}"])
    metrics.to_csv(out / "vaep_prediction_metrics.csv", index=False)

    scores = scores[["match_id", "possession", "vaep_max", "vaep_sum", "y", "split"]]
    scores.to_csv(out / "vaep_possession_scores.csv", index=False)
    print("\n=== VAEP-lite – bài toán dự đoán possession → sút ===")
    print(f"(horizon={horizon}; cột chính '{primary}' = cột có AUC-PR cao hơn trên val)")
    print(metrics.to_string(index=False, float_format=lambda v: f"{v:.4f}"))

    # --- Đóng góp cầu thủ theo trận + đối chiếu với xG+xA ---
    contrib = model.player_contributions_from_actions(av)
    names = events[events["player_id"].notna()].groupby("player_id")["player"].first()
    contrib["player"] = contrib["player_id"].map(names)
    gt = player_match_xg_xa(events)[["match_id", "team", "player_id", "xg", "xa", "xg_xa"]]
    contrib = contrib.merge(gt, on=["match_id", "team", "player_id"], how="left").fillna({"xg": 0, "xa": 0, "xg_xa": 0})
    contrib = contrib[["match_id", "team", "player_id", "player", "vaep_contrib", "xg", "xa", "xg_xa"]]
    contrib.to_csv(out / "vaep_player_match.csv", index=False)

    rho = []
    for (_, _), g in contrib.groupby(["match_id", "team"]):
        if len(g) >= 5 and g["xg_xa"].std() > 0:
            rho.append(spearmanr(g["vaep_contrib"], g["xg_xa"]).correlation)
    print(f"\nSpearman(VAEP-lite đóng góp, xG+xA) trung bình theo (trận, đội): {np.nanmean(rho):.3f} "
          f"(n={len(rho)} đội-trận)")

    season = contrib.groupby(["player_id", "player"]).agg(matches=("match_id", "nunique"),
                                                          vaep_total=("vaep_contrib", "sum"),
                                                          xg_xa_total=("xg_xa", "sum")).reset_index()
    season["vaep_per_match"] = season["vaep_total"] / season["matches"]
    season = season.sort_values("vaep_total", ascending=False)
    season.to_csv(out / "vaep_player_season.csv", index=False)
    print("\nTop 10 cầu thủ theo tổng VAEP-lite cả giải:")
    print(season.head(10).to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(f"\nKết quả lưu tại {out} (tổng thời gian {time.time() - t0:.1f}s)")
