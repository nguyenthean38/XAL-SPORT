"""Bước 7: huấn luyện GNN (GCN / GAT) dự đoán possession → sút và lập bảng benchmark.

Theo docs/DESIGN.md mục 4:
  * z-score ``x``/``edge_attr``/``u`` theo thống kê **train** (``compute_norm``/``apply_norm``),
    mean/std lưu trong checkpoint;
  * BCEWithLogits + ``pos_weight = n_neg/n_pos`` (train), Adam(lr, weight_decay), early stopping
    theo AUC-PR trên val (``patience``), tối đa ``epochs``; 3 seed (42, 43, 44) mỗi kiến trúc;
  * ngưỡng phân loại = ngưỡng tối đa F1 trên **val** (không nhìn test), lưu vào checkpoint;
  * GCN là baseline GNN thuần cấu trúc (GCNConv không nhận edge_attr) – có chủ đích, để đối chiếu với
    GAT dùng đặc trưng cạnh; không truyền edge_attr đã z-score làm edge_weight.

Đầu vào : data/processed/graphs/{train,val,test}.pt, outputs/xt_possession_scores.csv,
          outputs/vaep_possession_scores.csv
Đầu ra  : outputs/models/{gcn,gat}_seed{seed}.pt, outputs/gnn_predictions.csv,
          outputs/gnn_training_curves.png, outputs/model_comparison.csv (4 mô hình, CÙNG tập
          possession dựng được đồ thị, có cột n), outputs/model_comparison_full_baselines.csv
          (baseline trên tập possession đầy đủ để đối chiếu), outputs/roc_pr_test.png,
          outputs/gnn_ablation.csv (GAT không u / GAT không edge_attr, seed 42).

Chạy: ``python -X utf8 scripts/07_train_gnn.py [config.yaml] [--no-ablation] [--seeds 42 43 44]``
"""
import argparse
import copy
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve, set_seed  # noqa: E402
from xai_football.models.gnn import (  # noqa: E402
    GraphClassifier, compute_norm, feature_dims, normalise_all, save_model)
from xai_football.models.train_utils import (  # noqa: E402
    METRIC_NAMES, best_f1_threshold, classification_metrics, evaluate, train_epoch)

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("07_train_gnn")

SPLITS = ("train", "val", "test")
ARCHS = ("gcn", "gat")
BASELINES = {"xT": ("xt_possession_scores.csv", "xt_max"),
             "VAEP-lite": ("vaep_possession_scores.csv", "vaep_sum")}
# Bảng màu (dataviz skill, light): xT, VAEP-lite, GCN, GAT
COLORS = {"xT": "#2a78d6", "VAEP-lite": "#eb6834", "GCN": "#1baf7a", "GAT": "#eda100"}


# --------------------------------------------------------------------------- #
# Huấn luyện một mô hình
# --------------------------------------------------------------------------- #
def train_model(arch: str, seed: int, data: dict, dims: tuple, gcfg: dict, pos_weight: float,
                use_u: bool = True, use_edge_attr: bool = True, tag: str | None = None) -> dict:
    """Huấn luyện một (arch, seed); trả về dict gồm model (state tốt nhất), history, threshold, dự đoán.

    ``data`` = {split: list[Data] đã z-score}. ``use_u``/``use_edge_attr`` dùng cho ablation.
    """
    tag = tag or f"{arch}_seed{seed}"
    set_seed(seed)
    torch.manual_seed(seed)
    in_dim, edge_dim, u_dim = dims
    model = GraphClassifier(arch, in_dim, edge_dim, u_dim, hidden=int(gcfg["hidden"]),
                            layers=int(gcfg["layers"]), heads=int(gcfg["heads"]), dropout=float(gcfg["dropout"]))
    opt = torch.optim.Adam(model.parameters(), lr=float(gcfg["lr"]), weight_decay=float(gcfg["weight_decay"]))
    loss_fn = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([pos_weight], dtype=torch.float32))
    kw = dict(use_u=use_u, use_edge_attr=use_edge_attr)

    hist = {"epoch": [], "train_loss": [], "val_loss": [], "val_auc_pr": [], "val_auc_roc": []}
    best_auc_pr, best_epoch, best_state, bad = -1.0, 0, None, 0
    t0 = time.time()
    for ep in range(1, int(gcfg["epochs"]) + 1):
        tr_loss = train_epoch(model, data["train"], opt, loss_fn, int(gcfg["batch_size"]), **kw)
        yv, pv, v_loss = evaluate(model, data["val"], loss_fn, **kw)
        m = classification_metrics(yv, pv)
        hist["epoch"].append(ep); hist["train_loss"].append(tr_loss); hist["val_loss"].append(v_loss)
        hist["val_auc_pr"].append(m["auc_pr"]); hist["val_auc_roc"].append(m["auc_roc"])
        if m["auc_pr"] > best_auc_pr:
            best_auc_pr, best_epoch, bad = m["auc_pr"], ep, 0
            best_state = copy.deepcopy(model.state_dict())
        else:
            bad += 1
        if ep % 5 == 0 or ep == 1:
            log.info("[%s] epoch %3d  train_loss %.4f  val_loss %.4f  val AUC-PR %.4f  val AUC-ROC %.4f",
                     tag, ep, tr_loss, v_loss, m["auc_pr"], m["auc_roc"])
        if bad >= int(gcfg["patience"]):
            log.info("[%s] early stopping tại epoch %d (best_epoch=%d, val AUC-PR=%.4f)", tag, ep, best_epoch, best_auc_pr)
            break
    train_time = time.time() - t0
    model.load_state_dict(best_state)
    model.eval()

    # Ngưỡng = F1 tối đa trên val (mô hình tốt nhất)
    preds = {s: evaluate(model, data[s], **kw)[:2] for s in SPLITS}
    threshold, f1_val = best_f1_threshold(*preds["val"])
    log.info("[%s] xong %.1fs | best_epoch=%d | val AUC-PR=%.4f | ngưỡng F1-max(val)=%.3f (F1=%.3f)",
             tag, train_time, best_epoch, best_auc_pr, threshold, f1_val)
    return dict(model=model, history=hist, best_epoch=best_epoch, best_val_auc_pr=best_auc_pr,
                threshold=threshold, preds=preds, train_time=train_time, use_u=use_u, use_edge_attr=use_edge_attr)


# --------------------------------------------------------------------------- #
# Bảng so sánh
# --------------------------------------------------------------------------- #
def graph_keys(graphs_raw: dict) -> pd.DataFrame:
    """Khoá (match_id, possession, split, y) của mọi đồ thị – tập possession chung để so sánh."""
    rows = [{"match_id": int(g.match_id), "possession": int(g.possession), "split": s, "y": int(g.y.item())}
            for s in SPLITS for g in graphs_raw[s]]
    return pd.DataFrame(rows)


def load_baselines(out: Path) -> dict[str, pd.DataFrame]:
    """Đọc điểm possession của xT / VAEP-lite: DataFrame (match_id, possession, split, y, score)."""
    res = {}
    for name, (fn, col) in BASELINES.items():
        df = pd.read_csv(out / fn)
        res[name] = df[["match_id", "possession", "split", "y", col]].rename(columns={col: "score"})
    return res


def baseline_rows(name: str, df: pd.DataFrame) -> list[dict]:
    """Metric theo split của một baseline; ngưỡng = F1 tối đa trên val (std = 0 vì tất định)."""
    v = df[df["split"] == "val"]
    thr, _ = best_f1_threshold(v["y"].to_numpy(), v["score"].to_numpy())
    rows = []
    for s in SPLITS:
        d = df[df["split"] == s]
        m = classification_metrics(d["y"].to_numpy(), d["score"].to_numpy(), thr)
        row = {"model": name, "split": s, "n": len(d), "n_seeds": 1, "threshold": thr}
        for k in METRIC_NAMES:
            row[f"{k}_mean"], row[f"{k}_std"] = m[k], 0.0
        rows.append(row)
    return rows


def gnn_rows(name: str, runs: list[dict]) -> list[dict]:
    """Metric mean ± std qua seed của một kiến trúc GNN (F1/precision/… tại ngưỡng val của từng seed)."""
    rows = []
    for s in SPLITS:
        ms = [classification_metrics(*r["preds"][s], r["threshold"]) for r in runs]
        row = {"model": name, "split": s, "n": len(runs[0]["preds"][s][0]), "n_seeds": len(runs),
               "threshold": float(np.mean([r["threshold"] for r in runs]))}
        for k in METRIC_NAMES:
            vals = np.array([m[k] for m in ms])
            row[f"{k}_mean"], row[f"{k}_std"] = float(vals.mean()), float(vals.std(ddof=0))
        rows.append(row)
    return rows


def tidy_comparison(rows: list[dict]) -> pd.DataFrame:
    """Sắp xếp cột theo DESIGN.md: model, split, n, auc_roc_mean/std, auc_pr_mean/std, f1, precision, recall, accuracy."""
    df = pd.DataFrame(rows)
    df["f1"], df["precision"], df["recall"], df["accuracy"] = (
        df["f1_mean"], df["precision_mean"], df["recall_mean"], df["accuracy_mean"])
    cols = ["model", "split", "n", "auc_roc_mean", "auc_roc_std", "auc_pr_mean", "auc_pr_std",
            "f1", "precision", "recall", "accuracy", "f1_std", "n_seeds", "threshold"]
    return df[cols]


# --------------------------------------------------------------------------- #
# Hình vẽ
# --------------------------------------------------------------------------- #
def _style(ax):
    ax.grid(True, color="#e5e4e0", linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#c3c2b7")
    ax.tick_params(colors="#52514e", labelsize=9)


def plot_training_curves(runs: dict[str, list[dict]], path: Path) -> None:
    """Val AUC-PR theo epoch: mỗi kiến trúc một đường trung bình ± std qua seed (NaN khi seed đã dừng sớm)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 4.5), facecolor="#fcfcfb")
    ax.set_facecolor("#fcfcfb")
    for arch, rs in runs.items():
        L = max(len(r["history"]["val_auc_pr"]) for r in rs)
        M = np.full((len(rs), L), np.nan)
        for i, r in enumerate(rs):
            h = r["history"]["val_auc_pr"]
            M[i, :len(h)] = h
        mean, std = np.nanmean(M, 0), np.nanstd(M, 0)
        ep = np.arange(1, L + 1)
        c = COLORS[arch.upper()]
        ax.plot(ep, mean, color=c, linewidth=2, label=f"{arch.upper()} (trung bình {len(rs)} seed)")
        ax.fill_between(ep, mean - std, mean + std, color=c, alpha=0.18, linewidth=0)
        for r in rs:
            ax.plot(r["best_epoch"], r["history"]["val_auc_pr"][r["best_epoch"] - 1], "o", color=c, ms=5,
                    markeredgecolor="#fcfcfb", markeredgewidth=1.2)
    ax.set_xlabel("Epoch", color="#52514e")
    ax.set_ylabel("AUC-PR trên tập val", color="#52514e")
    ax.set_title("Đường học GNN – val AUC-PR theo epoch (dải = ± 1 std qua seed, chấm = best_epoch)",
                 fontsize=10, color="#0b0b0b", loc="left")
    ax.legend(frameon=False, fontsize=9)
    _style(ax)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_roc_pr(curves: dict[str, tuple[np.ndarray, np.ndarray]], path: Path) -> None:
    """ROC và PR trên test cho 4 mô hình (cùng tập possession)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score, roc_curve

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.6), facecolor="#fcfcfb")
    for name, (y, p) in curves.items():
        c = COLORS[name]
        fpr, tpr, _ = roc_curve(y, p)
        a1.plot(fpr, tpr, color=c, linewidth=2, label=f"{name} (AUC = {roc_auc_score(y, p):.3f})")
        prec, rec, _ = precision_recall_curve(y, p)
        a2.step(rec, prec, where="post", color=c, linewidth=2,
                label=f"{name} (AP = {average_precision_score(y, p):.3f})")
    a1.plot([0, 1], [0, 1], color="#c3c2b7", linewidth=1, linestyle="--")
    pos_rate = float(np.mean(next(iter(curves.values()))[0]))
    a2.axhline(pos_rate, color="#c3c2b7", linewidth=1, linestyle="--")
    a2.text(0.01, pos_rate + 0.01, f"tỉ lệ dương = {pos_rate:.3f}", fontsize=8, color="#52514e")
    a1.set_xlabel("False positive rate", color="#52514e"); a1.set_ylabel("True positive rate", color="#52514e")
    a2.set_xlabel("Recall", color="#52514e"); a2.set_ylabel("Precision", color="#52514e")
    a1.set_title("ROC – tập test", fontsize=10, loc="left", color="#0b0b0b")
    a2.set_title("Precision–Recall – tập test", fontsize=10, loc="left", color="#0b0b0b")
    for ax in (a1, a2):
        ax.set_facecolor("#fcfcfb"); ax.set_xlim(0, 1); ax.set_ylim(0, 1.02)
        ax.legend(frameon=False, fontsize=8, loc="lower right" if ax is a1 else "upper right")
        _style(ax)
    n = len(next(iter(curves.values()))[0])
    fig.suptitle(f"So sánh 4 mô hình trên CÙNG {n} possession test dựng được đồ thị (GNN: seed 42)",
                 fontsize=10, color="#52514e", x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def parse_args():
    ap = argparse.ArgumentParser(description="Bước 7 – huấn luyện GNN và lập bảng benchmark")
    ap.add_argument("config", nargs="?", default=None, help="đường dẫn config.yaml")
    ap.add_argument("--seeds", nargs="+", type=int, default=[42, 43, 44])
    ap.add_argument("--no-ablation", action="store_true", help="bỏ qua ablation GAT (u=None / edge_attr=0)")
    ap.add_argument("--patience", type=int, default=None, help="ghi đè patience trong config")
    ap.add_argument("--epochs", type=int, default=None, help="ghi đè epochs (chạy thử nhanh)")
    return ap.parse_args()


if __name__ == "__main__":
    args = parse_args()
    t_all = time.time()
    cfg = load_config(args.config)
    gcfg = dict(cfg["gnn"])
    if args.patience is not None:
        gcfg["patience"] = args.patience
        log.info("Ghi đè patience = %d", args.patience)
    if args.epochs is not None:
        gcfg["epochs"] = args.epochs
        log.info("Ghi đè epochs = %d", args.epochs)
    proc, out = resolve(cfg, "data.processed_dir"), resolve(cfg, "outputs_dir")
    model_dir = out / "models"
    model_dir.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(max(1, torch.get_num_threads()))

    # --- Dữ liệu & chuẩn hoá theo train ---
    graphs_raw = {s: torch.load(proc / "graphs" / f"{s}.pt", weights_only=False) for s in SPLITS}
    for s in SPLITS:
        log.info("%s: %d đồ thị, pos_rate %.4f", s, len(graphs_raw[s]), np.mean([g.y.item() for g in graphs_raw[s]]))
    norm = compute_norm(graphs_raw["train"])
    data = {s: normalise_all(graphs_raw[s], norm) for s in SPLITS}
    dims = feature_dims(graphs_raw["train"])
    y_tr = np.array([g.y.item() for g in graphs_raw["train"]])
    pos_weight = float((len(y_tr) - y_tr.sum()) / y_tr.sum())
    log.info("F_node=%d F_edge=%d F_graph=%d | pos_weight = n_neg/n_pos = %.3f", *dims, pos_weight)

    # --- Huấn luyện 2 kiến trúc x 3 seed ---
    runs: dict[str, list[dict]] = {a: [] for a in ARCHS}
    pred_rows = []
    keys = {s: [(int(g.match_id), int(g.possession)) for g in graphs_raw[s]] for s in SPLITS}
    for arch in ARCHS:
        for seed in args.seeds:
            r = train_model(arch, seed, data, dims, gcfg, pos_weight)
            runs[arch].append(r)
            save_model(r["model"], norm, model_dir / f"{arch}_seed{seed}.pt", threshold=r["threshold"],
                       extra={"history": r["history"], "best_epoch": r["best_epoch"], "seed": seed,
                              "best_val_auc_pr": r["best_val_auc_pr"], "train_time_s": r["train_time"],
                              "pos_weight": pos_weight, "train_cfg": gcfg})
            for s in SPLITS:
                y, p = r["preds"][s]
                for (mid, pid), yy, pp in zip(keys[s], y, p):
                    pred_rows.append({"model": arch, "seed": seed, "match_id": mid, "possession": pid,
                                      "split": s, "y": int(yy), "y_hat": float(pp)})
    pd.DataFrame(pred_rows).to_csv(out / "gnn_predictions.csv", index=False)
    plot_training_curves(runs, out / "gnn_training_curves.png")

    # --- Bảng so sánh trên CÙNG tập possession có đồ thị ---
    gk = graph_keys(graphs_raw)
    base = load_baselines(out)
    rows, full_rows = [], []
    for name, df in base.items():
        full_rows += baseline_rows(name, df)
        merged = gk.merge(df.drop(columns=["split", "y"]), on=["match_id", "possession"], how="left")
        assert merged["score"].notna().all(), f"{name}: thiếu điểm cho một số possession có đồ thị"
        assert len(merged) == len(gk)
        rows += baseline_rows(name, merged)
        base[name] = merged
    for arch in ARCHS:
        rows += gnn_rows(arch.upper(), runs[arch])
    comp = tidy_comparison(rows)
    comp.to_csv(out / "model_comparison.csv", index=False)
    full = tidy_comparison(full_rows)
    full.to_csv(out / "model_comparison_full_baselines.csv", index=False)

    # --- ROC / PR trên test (GNN seed 42 hoặc seed đầu tiên) ---
    curves = {}
    for name, df in base.items():
        d = df[df["split"] == "test"]
        curves[name] = (d["y"].to_numpy(), d["score"].to_numpy())
    for arch in ARCHS:
        r0 = runs[arch][args.seeds.index(42)] if 42 in args.seeds else runs[arch][0]
        curves[arch.upper()] = r0["preds"]["test"]
    plot_roc_pr(curves, out / "roc_pr_test.png")

    # --- Ablation GAT (seed 42): không u / không edge_attr ---
    if not args.no_ablation and gcfg.get("run_ablation", True):
        seed0 = 42 if 42 in args.seeds else args.seeds[0]
        full_gat = runs["gat"][args.seeds.index(seed0)]
        abl = [{"model_variant": "GAT (đầy đủ)", "seed": seed0,
                **{f"{k}_test": v for k, v in classification_metrics(*full_gat["preds"]["test"], full_gat["threshold"]).items()},
                "auc_pr_val": full_gat["best_val_auc_pr"], "best_epoch": full_gat["best_epoch"]}]
        variants = {"GAT không u (u=None)": dict(use_u=False, use_edge_attr=True),
                    "GAT không edge_attr (edge_attr=0)": dict(use_u=True, use_edge_attr=False)}
        for vname, kw in variants.items():
            tag = "gat_ablation_" + ("no_u" if not kw["use_u"] else "no_edge")
            r = train_model("gat", seed0, data, dims, gcfg, pos_weight, tag=tag, **kw)
            save_model(r["model"], norm, model_dir / f"{tag}_seed{seed0}.pt", threshold=r["threshold"],
                       extra={"history": r["history"], "best_epoch": r["best_epoch"], "seed": seed0,
                              "ablation": kw, "best_val_auc_pr": r["best_val_auc_pr"]})
            abl.append({"model_variant": vname, "seed": seed0,
                        **{f"{k}_test": v for k, v in classification_metrics(*r["preds"]["test"], r["threshold"]).items()},
                        "auc_pr_val": r["best_val_auc_pr"], "best_epoch": r["best_epoch"]})
        abl_df = pd.DataFrame(abl)[["model_variant", "seed", "auc_roc_test", "auc_pr_test", "f1_test",
                                    "auc_pr_val", "best_epoch"]]
        abl_df.to_csv(out / "gnn_ablation.csv", index=False)
        print("\n=== Ablation GAT (seed %d, test) ===" % seed0)
        print(abl_df.to_string(index=False, float_format=lambda v: f"{v:.4f}"))

    # --- Tóm tắt ---
    print("\n=== So sánh mô hình trên CÙNG tập possession có đồ thị (model_comparison.csv) ===")
    print(comp.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
    print("\n=== Baseline trên tập possession đầy đủ (model_comparison_full_baselines.csv) ===")
    print(full[full["split"] == "test"].to_string(index=False, float_format=lambda v: f"{v:.4f}"))
    print("\n=== Huấn luyện GNN ===")
    for arch in ARCHS:
        be = [r["best_epoch"] for r in runs[arch]]
        tt = [r["train_time"] for r in runs[arch]]
        va = [r["best_val_auc_pr"] for r in runs[arch]]
        print(f"{arch.upper()}: best_epoch = {be} (TB {np.mean(be):.1f}) | thời gian/seed = "
              f"{np.mean(tt):.0f}s ± {np.std(tt):.0f}s | val AUC-PR = {np.mean(va):.4f} ± {np.std(va):.4f} | "
              f"patience = {gcfg['patience']}")
    print(f"\nKết quả lưu tại {out} (tổng thời gian {time.time() - t_all:.0f}s)")
