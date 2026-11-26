"""Bước 18: kiểm thử ĐẦY ĐỦ trên giải ngoài (FIFA World Cup 2022) bằng các mô hình đã huấn luyện trên UEFA Euro 2024.

Không huấn luyện lại GNN. Mọi thứ học được đều lấy nguyên từ giải nguồn: trọng số GAT / GCN (3 seed), thống kê chuẩn hoá
z-score và ngưỡng phân loại lưu trong checkpoint, siêu tham số GNNExplainer, hàm giá trị Shapley đã chọn trên val Euro.
Hai baseline xT và VAEP-lite được fit lại trên train Euro (đúng như bước 03 / 06, vì hai bước đó không lưu mô hình) rồi
áp sang World Cup, để cả bốn mô hình đứng trên cùng một điều kiện "học ở Euro, thử ở World Cup".

Bước này vừa CHẠY LẠI suy luận từ checkpoint để đối chiếu với số đã lưu của các bước 10 – 15, vừa bổ sung phần còn thiếu:

  predict   A. Nguồn gốc: mã băm checkpoint, số trận / possession / đồ thị, kiểm tra hai giải không có trận chung.
            B. Dự đoán possession → sút trên cả 64 trận: AUC-ROC, AUC-PR, Brier, log-loss, ECE, và tại ngưỡng của Euro:
               precision / recall / F1 / ma trận nhầm lẫn. Khoảng tin cậy 95% bootstrap theo trận. Đường ROC, PR, độ hiệu
               chỉnh; phân tích theo vòng đấu, kiểu mở đầu pha bóng, số cầu thủ tham gia; AUC từng trận.
  shapley   C. Bảng v(S) của mọi nhóm con cho cả 9.293 pha bóng (hàm giá trị đã chọn), lưu lại để trang web cho bật / tắt
               cầu thủ; đối chiếu φ với bước 11, kiểm tra Σφ = ŷ − v(∅).
            D. Phép thử xoá cầu thủ trên MỌI pha bóng (bước 12 chỉ chạy trên phần "test" ≈ 1/7 số pha bóng).
  explainer E. Fidelity / sparsity của GNNExplainer trên mọi pha bóng; giải thích lại vài lô đầu với cùng seed để kiểm
               tra mask đã lưu có lặp lại được không.
  report    Gộp thành summary.json (kèm danh sách phép đối chiếu đạt / không đạt).

Dùng: python -X utf8 scripts/18_external_test.py config_wc2022.yaml --source-config config.yaml [--stage all]
Đầu ra: outputs/wc2022/full_test/
"""
import argparse
import hashlib
import json
import logging
import platform
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football import evaluation as ev  # noqa: E402
from xai_football.baselines.vaep_lite import VaepLite  # noqa: E402
from xai_football.baselines.xt import ExpectedThreat  # noqa: E402
from xai_football.config import load_config, resolve, set_seed  # noqa: E402
from xai_football.credit import deletion_drops  # noqa: E402
from xai_football.explain.gnn_explainer import build_explainer, explain_batch  # noqa: E402
from xai_football.explain.metrics import fidelity, random_fidelity  # noqa: E402
from xai_football.explain.shapley import coalition_values, efficiency_gap, shapley_from_values  # noqa: E402
from xai_football.graphs.possession_graph import GRAPH_FEATURES, PLAY_PATTERNS  # noqa: E402
from xai_football.models.gnn import apply_norm, load_model, predict_graphs  # noqa: E402
from xai_football.models.train_utils import best_f1_threshold  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("external_test")

SEEDS = (42, 43, 44)
ARCHS = ("gat", "gcn")
PKEY = ["match_id", "possession"]
STAGE_VI = {"Group Stage": "Vòng bảng", "Round of 16": "Vòng 1/8", "Quarter-finals": "Tứ kết", "Semi-finals": "Bán kết",
            "3rd Place Final": "Tranh hạng ba", "Final": "Chung kết"}


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default="config_wc2022.yaml")
    ap.add_argument("--source-config", default="config.yaml", help="config của giải đã huấn luyện mô hình")
    ap.add_argument("--stage", default="all", choices=["all", "predict", "shapley", "explainer", "report"])
    ap.add_argument("--n-boot", type=int, default=2000, help="số lần bootstrap theo trận")
    ap.add_argument("--repro-batches", type=int, default=4, help="số lô GNNExplainer chạy lại để kiểm tra lặp lại")
    return ap.parse_args()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def load_graphs(proc: Path) -> list:
    out = []
    for s in ("train", "val", "test"):
        gs = torch.load(proc / "graphs" / f"{s}.pt", weights_only=False)
        for g in gs:
            g.split = s
        out.extend(gs)
    return out


def graph_frame(graphs: list) -> pd.DataFrame:
    u_pp = [GRAPH_FEATURES.index(f"pp_{i}") for i in range(len(PLAY_PATTERNS))]
    return pd.DataFrame({
        "match_id": [int(g.match_id) for g in graphs], "possession": [int(g.possession) for g in graphs],
        "team": [str(g.team) for g in graphs], "split": [g.split for g in graphs],
        "y": [float(g.y.view(-1)[0]) for g in graphs], "n_players": [int(g.x.size(0)) for g in graphs],
        "n_edges": [int(g.edge_index.size(1)) for g in graphs],
        "play_pattern": [PLAY_PATTERNS[int(np.argmax(g.u.view(-1)[u_pp].numpy()))] for g in graphs],
        "period2": [int(g.u.view(-1)[GRAPH_FEATURES.index("period")] > 0.5) for g in graphs]})


def write_json(path: Path, obj) -> None:
    def clean(o):
        if isinstance(o, dict):
            return {str(k): clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [clean(v) for v in o]
        if isinstance(o, (np.floating, float)):
            return None if not np.isfinite(o) else float(o)
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.bool_,)):
            return bool(o)
        return o
    path.write_text(json.dumps(clean(obj), ensure_ascii=False, indent=2), encoding="utf-8")


def check(name: str, value: float, tol: float, detail: str = "") -> dict:
    ok = bool(np.isfinite(value) and abs(value) <= tol)
    (log.info if ok else log.error)("%s %s: %.3g (ngưỡng %.0e) %s", "ĐẠT  " if ok else "LỆCH ", name, value, tol, detail)
    return {"check": name, "value": float(value), "tolerance": tol, "passed": ok, "detail": detail}


# --------------------------------------------------------------------------- #
# B. dự đoán
# --------------------------------------------------------------------------- #
def full_metrics(y: np.ndarray, s: np.ndarray, threshold: float | None, is_prob: bool) -> dict:
    out = {"n": int(len(y)), "n_pos": int(y.sum()), "pos_rate": float(y.mean()),
           "auc_roc": ev.auc_roc(y, s), "auc_pr": ev.average_precision(y, s)}
    if is_prob:
        out.update(brier=ev.brier(y, s), log_loss=ev.log_loss(y, s), ece=ev.expected_calibration_error(y, s),
                   mean_pred=float(np.mean(s)))
    if threshold is not None:
        out["threshold"] = float(threshold)
        out.update(ev.threshold_metrics(y, s, threshold))
    return out


def euro_baselines(cfg_s: dict, cfg_t: dict, keys_t: pd.DataFrame) -> tuple[pd.DataFrame, dict, list]:
    """Fit xT và VAEP-lite trên train Euro (như bước 03 / 06), chấm possession World Cup.
    Trả (điểm possession WC, ngưỡng F1 tối đa trên val Euro, các phép đối chiếu với bước 03 / 06)."""
    proc_s, out_s, proc_t = resolve(cfg_s, "data.processed_dir"), resolve(cfg_s, "outputs_dir"), resolve(cfg_t, "data.processed_dir")
    ev_s = pd.read_parquet(proc_s / "events.parquet")
    poss_s = pd.read_parquet(proc_s / "possessions.parquet")
    split_s = json.load(open(proc_s / "split.json", encoding="utf-8"))
    ev_t = pd.read_parquet(proc_t / "events.parquet")
    poss_t = pd.read_parquet(proc_t / "possessions.parquet")
    train_s = ev_s[ev_s["match_id"].isin(split_s["train"])]
    checks = []

    xt = ExpectedThreat(cfg_s["xt"]["grid_x"], cfg_s["xt"]["grid_y"], cfg_s["xt"]["n_iter"]).fit(train_s)
    checks.append(check("lưới xT fit lại trên train Euro so với bước 03", float(np.abs(xt.xt - np.load(out_s / "xt_grid.npy")).max()), 1e-12))
    xt_t = xt.possession_scores(ev_t, poss_t)[PKEY + ["xt_max"]].rename(columns={"xt_max": "xt_euro"})

    set_seed(cfg_s["seed"])
    vaep = VaepLite(horizon=int(cfg_s["vaep_lite"]["horizon"]), seed=cfg_s["seed"]).fit(train_s)
    col = str(pd.read_csv(out_s / "vaep_prediction_metrics.csv")["score_col"].iloc[0])     # cột chính đã chọn trên val Euro
    vs = vaep.possession_scores(ev_s, poss_s).merge(pd.read_csv(out_s / "vaep_possession_scores.csv"), on=PKEY, suffixes=("", "_saved"))
    checks.append(check("điểm VAEP-lite fit lại trên train Euro so với bước 06", float((vs[col] - vs[f"{col}_saved"]).abs().max()), 1e-9))
    vaep_t = vaep.possession_scores(ev_t, poss_t)[PKEY + [col]].rename(columns={col: "vaep_euro"})

    # ngưỡng: F1 tối đa trên val Euro, trên đúng tập possession dựng được đồ thị (như bảng benchmark của bước 07)
    gk = pd.read_csv(out_s / "gnn_predictions.csv")
    gk = gk[(gk.model == "gat") & (gk.seed == 42) & (gk.split == "val")][PKEY + ["y"]]
    xs = pd.read_csv(out_s / "xt_possession_scores.csv")[PKEY + ["xt_max"]]
    v = gk.merge(xs, on=PKEY).merge(vs[PKEY + [f"{col}_saved"]], on=PKEY)
    thr = {"xt_euro": best_f1_threshold(v.y.to_numpy(), v.xt_max.to_numpy())[0],
           "vaep_euro": best_f1_threshold(v.y.to_numpy(), v[f"{col}_saved"].to_numpy())[0]}
    scores = keys_t[PKEY].merge(xt_t, on=PKEY, how="left").merge(vaep_t, on=PKEY, how="left")
    assert scores[["xt_euro", "vaep_euro"]].notna().all().all(), "thiếu điểm baseline cho một số possession"
    info = {"vaep_score_col": col, "vaep_n_train_actions": int(vaep.n_train_), "vaep_n_trees": int(vaep.model.n_iter_)}
    return scores, {**thr, **info}, checks


def stage_predict(args, cfg_t, cfg_s, fdir: Path) -> None:
    proc_t, out_t, out_s = resolve(cfg_t, "data.processed_dir"), resolve(cfg_t, "outputs_dir"), resolve(cfg_s, "outputs_dir")
    raw_t, raw_s = resolve(cfg_t, "data.raw_dir"), resolve(cfg_s, "data.raw_dir")
    graphs = load_graphs(proc_t)
    keys = graph_frame(graphs)
    y = keys.y.to_numpy()
    checks = []

    # ---------------- A. nguồn gốc ----------------
    m_t, m_s = pd.read_parquet(raw_t / "matches.parquet"), pd.read_parquet(raw_s / "matches.parquet")
    events_t = pd.read_parquet(proc_t / "events.parquet", columns=["match_id", "player_id", "team"])
    poss_t = pd.read_parquet(proc_t / "possessions.parquet")
    split_s = json.load(open(resolve(cfg_s, "data.processed_dir") / "split.json", encoding="utf-8"))
    overlap = sorted(set(m_t.match_id) & set(m_s.match_id))
    checks.append(check("số trận chung giữa giải nguồn và giải ngoài", len(overlap), 0))
    checks.append(check("số trận có đồ thị so với số trận của giải", keys.match_id.nunique() - len(m_t), 0))
    ckpts = {}
    for arch in ARCHS:
        for seed in SEEDS:
            p = out_s / "models" / f"{arch}_seed{seed}.pt"
            c = torch.load(p, map_location="cpu", weights_only=False)
            ckpts[f"{arch}_seed{seed}"] = {
                "file": str(p.relative_to(Path(cfg_s["_root"]))).replace("\\", "/"), "sha256": sha256(p), "bytes": p.stat().st_size,
                "threshold_val_source": float(c["threshold"]), "best_epoch": int(c.get("best_epoch", -1)),
                "best_val_auc_pr": float(c.get("best_val_auc_pr", float("nan"))), "pos_weight": float(c.get("pos_weight", float("nan"))),
                "n_parameters": int(sum(v.numel() for k, v in c["state_dict"].items() if "num_batches_tracked" not in k)),
                "hparams": c["hparams"], "train_cfg": c.get("train_cfg", {}),
                "history": {k: [float(x) for x in v] for k, v in c.get("history", {}).items()}}
    prov = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "source": {"competition": cfg_s["data"]["competitions"][0]["name"], "n_matches": int(len(m_s)),
                   "split_matches": {k: len(v) for k, v in split_s.items()}},
        "target": {"competition": cfg_t["data"]["competitions"][0]["name"], "n_matches": int(len(m_t)),
                   "n_teams": int(pd.concat([m_t.home_team, m_t.away_team]).nunique()),
                   "n_events": int(len(events_t)), "n_players": int(events_t.player_id.nunique()),
                   "n_possessions": int(len(poss_t)), "n_possessions_with_shot": int(poss_t.y.sum()),
                   "n_graphs": int(len(keys)), "n_graphs_with_shot": int(y.sum()), "pos_rate_graphs": float(y.mean()),
                   "n_possessions_without_graph": int(len(poss_t) - len(keys)),
                   "mean_players_per_graph": float(keys.n_players.mean()), "max_players_per_graph": int(keys.n_players.max()),
                   "mean_edges_per_graph": float(keys.n_edges.mean()),
                   "date_first": str(m_t.match_date.min()), "date_last": str(m_t.match_date.max())},
        "matches_in_both_competitions": overlap,
        "checkpoints": ckpts,
        "software": {"python": platform.python_version(), "torch": torch.__version__,
                     "torch_geometric": __import__("torch_geometric").__version__, "numpy": np.__version__,
                     "pandas": pd.__version__, "sklearn": __import__("sklearn").__version__},
        "preprocess": cfg_t["preprocess"], "note": "Không tham số nào được học hay tinh chỉnh trên World Cup 2022.",
    }
    write_json(fdir / "provenance.json", prov)

    # ---------------- B. dự đoán ----------------
    pred = keys.copy()
    thr = {}
    for arch in ARCHS:
        for seed in SEEDS:
            model, norm, hp = load_model(out_s / "models" / f"{arch}_seed{seed}.pt")
            pred[f"{arch}_{seed}"] = predict_graphs(model, graphs, norm).astype(np.float64)
            thr[f"{arch}_{seed}"] = float(hp["threshold"])
        pred[f"{arch}_mean"] = pred[[f"{arch}_{s}" for s in SEEDS]].mean(1)
        thr[f"{arch}_mean"] = float(np.mean([thr[f"{arch}_{s}"] for s in SEEDS]))
    saved = pd.read_csv(out_t / "generalization_yhat.csv").merge(pred[PKEY + ["gat_42", "gcn_42"]], on=PKEY)
    checks.append(check("ŷ GAT seed 42 chạy lại so với bước 10", float((saved.y_hat_gat - saved.gat_42).abs().max()), 1e-6, f"{len(saved)} possession"))
    checks.append(check("ŷ GCN seed 42 chạy lại so với bước 10", float((saved.y_hat_gcn - saved.gcn_42).abs().max()), 1e-6))
    checks.append(check("số possession khớp bước 10", len(saved) - len(pred), 0))

    base_e, binfo, bchecks = euro_baselines(cfg_s, cfg_t, keys)
    checks += bchecks
    pred = pred.merge(base_e, on=PKEY, how="left")
    thr.update(xt_euro=binfo["xt_euro"], vaep_euro=binfo["vaep_euro"])
    # baseline fit trong chính World Cup (bước 03 / 06 với config_wc2022): chỉ phần "test" của WC là chưa thấy với chúng
    xin = pd.read_csv(out_t / "xt_possession_scores.csv")[PKEY + ["xt_max"]].rename(columns={"xt_max": "xt_wc"})
    vin = pd.read_csv(out_t / "vaep_possession_scores.csv")[PKEY + [binfo["vaep_score_col"]]].rename(columns={binfo["vaep_score_col"]: "vaep_wc"})
    pred = pred.merge(xin, on=PKEY, how="left").merge(vin, on=PKEY, how="left")
    stage = m_t.set_index("match_id")["competition_stage"]
    pred["stage"] = pred.match_id.map(stage)
    pred.to_csv(fdir / "predictions.csv", index=False)

    MODELS = {  # cột điểm: (tên, nơi học, điểm có phải xác suất không)
        **{f"gat_{s}": (f"GAT seed {s}", "Euro 2024", True) for s in SEEDS}, "gat_mean": ("GAT, trung bình xác suất 3 seed", "Euro 2024", True),
        **{f"gcn_{s}": (f"GCN seed {s}", "Euro 2024", True) for s in SEEDS}, "gcn_mean": ("GCN, trung bình xác suất 3 seed", "Euro 2024", True),
        "xt_euro": ("xT", "Euro 2024", False), "vaep_euro": ("VAEP-lite", "Euro 2024", False),
        "xt_wc": ("xT", "train World Cup 2022", False), "vaep_wc": ("VAEP-lite", "train World Cup 2022", False)}
    subsets = {"mọi trận (64)": np.ones(len(pred), bool), "phần test của World Cup": (pred.split == "test").to_numpy()}
    rows = []
    for col, (name, src, is_prob) in MODELS.items():
        for sname, mask in subsets.items():
            m = full_metrics(y[mask], pred[col].to_numpy()[mask], thr.get(col), is_prob)
            rows.append({"column": col, "model": name, "trained_on": src, "subset": sname, "n_matches": int(pred.match_id[mask].nunique()),
                         "unseen": src == "Euro 2024" or sname.startswith("phần test"), **m})
    met = pd.DataFrame(rows)
    met.to_csv(fdir / "classification_metrics.csv", index=False)

    # trung bình ± độ lệch chuẩn qua 3 seed (cách báo cáo của bước 07 / 10)
    seeds = met[met.column.str.match(r"^(gat|gcn)_\d+$")].assign(arch=lambda d: d.column.str[:3].str.upper())
    num = ["auc_roc", "auc_pr", "brier", "log_loss", "ece", "precision", "recall", "f1", "accuracy", "balanced_accuracy"]
    summ = seeds.groupby(["arch", "subset"])[num].agg(["mean", lambda v: v.std(ddof=0)])
    summ.columns = [f"{a}_{'mean' if b == 'mean' else 'std'}" for a, b in summ.columns]
    summ = summ.reset_index()
    summ.to_csv(fdir / "classification_summary_seeds.csv", index=False)
    old = pd.read_csv(out_t / "generalization.csv").set_index("model")
    new = summ[summ.subset == "mọi trận (64)"].set_index("arch")
    for a in ("GAT", "GCN"):
        checks.append(check(f"AUC-ROC trung bình 3 seed của {a} so với bước 10", float(new.loc[a, "auc_roc_mean"] - old.loc[a, "auc_roc_mean"]), 1e-6))
        checks.append(check(f"AUC-PR trung bình 3 seed của {a} so với bước 10", float(new.loc[a, "auc_pr_mean"] - old.loc[a, "auc_pr_mean"]), 1e-6))

    # khoảng tin cậy 95% bootstrap theo trận: từng mô hình và hiệu (GAT seed 42 − mô hình khác)
    main_cols = ["gat_42", "gat_mean", "gcn_42", "xt_euro", "vaep_euro"]
    S = pred[main_cols].to_numpy()

    def stat(idx):
        yy = y[idx]
        return [f(yy, S[idx, j]) for j in range(S.shape[1]) for f in (ev.auc_roc, ev.average_precision)]

    t0 = time.time()
    boot = ev.cluster_bootstrap(pred.match_id.to_numpy(), stat, n_boot=args.n_boot, seed=cfg_t["seed"])
    log.info("Bootstrap theo trận: %d lần, %.0f s", args.n_boot, time.time() - t0)
    point = np.array(stat(np.arange(len(y))))
    ci = []
    for j, col in enumerate(main_cols):
        for k, metric in enumerate(("auc_roc", "auc_pr")):
            b = boot[:, 2 * j + k]
            row = {"column": col, "model": MODELS[col][0], "metric": metric, "value": point[2 * j + k],
                   "ci_low": np.nanpercentile(b, 2.5), "ci_high": np.nanpercentile(b, 97.5), "n_boot": args.n_boot, "n_clusters": 64}
            if col != "gat_42":
                d = boot[:, k] - b                                        # GAT seed 42 − mô hình này, cùng mẫu bootstrap
                row.update(gat42_minus_this=point[k] - point[2 * j + k], diff_ci_low=np.nanpercentile(d, 2.5),
                           diff_ci_high=np.nanpercentile(d, 97.5), diff_p_two_sided=float(min(1.0, 2 * min((d <= 0).mean(), (d >= 0).mean()))))
            ci.append(row)
    pd.DataFrame(ci).to_csv(fdir / "classification_ci.csv", index=False)

    # đường cong và độ hiệu chỉnh
    curves = {"roc": {}, "pr": {}, "calibration": {}, "histogram": {}, "threshold": thr, "pos_rate": float(y.mean())}
    for col in ("gat_42", "gcn_42", "xt_euro", "vaep_euro"):
        curves["roc"][col] = ev.roc_points(y, pred[col].to_numpy())
        curves["pr"][col] = ev.pr_points(y, pred[col].to_numpy())
    for col in ("gat_42", "gat_mean", "gcn_42"):
        p = pred[col].to_numpy()
        curves["calibration"][col] = ev.calibration_bins(y, p, 10)
        edges = np.linspace(0, 1, 21)
        curves["histogram"][col] = {"edges": edges.tolist(), "neg": np.histogram(p[y == 0], edges)[0].tolist(),
                                    "pos": np.histogram(p[y == 1], edges)[0].tolist()}
    write_json(fdir / "curves.json", curves)

    # phân tích theo nhóm (GAT seed 42 là mô hình dùng cho mọi bước giải thích)
    def bucket(n):
        return "2" if n == 2 else "3" if n == 3 else "4" if n == 4 else "5–6" if n <= 6 else "7–8" if n <= 8 else "9–11"
    pred["players_bucket"] = pred.n_players.map(bucket)
    pred["phase"] = np.where(pred.stage == "Group Stage", "Vòng bảng", "Vòng loại trực tiếp")
    pred["half"] = np.where(pred.period2 == 1, "Hiệp 2 trở đi", "Hiệp 1")
    rows = []
    for dim, colname in (("Giai đoạn", "phase"), ("Vòng đấu", "stage"), ("Kiểu mở đầu pha bóng", "play_pattern"),
                         ("Số cầu thủ tham gia", "players_bucket"), ("Hiệp", "half"), ("Phần chia của World Cup", "split")):
        for val, d in pred.groupby(colname, sort=False):
            yy = d.y.to_numpy()
            r = {"dimension": dim, "group": STAGE_VI.get(val, val), "n_matches": int(d.match_id.nunique())}
            r.update(full_metrics(yy, d.gat_42.to_numpy(), thr["gat_42"], True))
            r["auc_roc_gcn"] = ev.auc_roc(yy, d.gcn_42.to_numpy())
            r["auc_roc_xt_euro"], r["auc_roc_vaep_euro"] = ev.auc_roc(yy, d.xt_euro.to_numpy()), ev.auc_roc(yy, d.vaep_euro.to_numpy())
            r["auc_pr_xt_euro"], r["auc_pr_vaep_euro"] = ev.average_precision(yy, d.xt_euro.to_numpy()), ev.average_precision(yy, d.vaep_euro.to_numpy())
            rows.append(r)
    pd.DataFrame(rows).to_csv(fdir / "classification_breakdown.csv", index=False)

    mi = m_t.set_index("match_id")
    rows = []
    for mid, d in pred.groupby("match_id"):
        yy = d.y.to_numpy()
        rows.append({"match_id": int(mid), "match_date": str(mi.loc[mid, "match_date"]), "stage": mi.loc[mid, "competition_stage"],
                     "home_team": mi.loc[mid, "home_team"], "away_team": mi.loc[mid, "away_team"],
                     "home_score": int(mi.loc[mid, "home_score"]), "away_score": int(mi.loc[mid, "away_score"]),
                     "wc_split": d.split.iloc[0], **full_metrics(yy, d.gat_42.to_numpy(), thr["gat_42"], True),
                     "auc_roc_gat_mean": ev.auc_roc(yy, d.gat_mean.to_numpy()), "auc_roc_vaep_euro": ev.auc_roc(yy, d.vaep_euro.to_numpy())})
    pd.DataFrame(rows).sort_values("match_date").to_csv(fdir / "classification_per_match.csv", index=False)

    write_json(fdir / "checks_predict.json", checks)
    write_json(fdir / "baseline_info.json", binfo)
    show = met[met.subset == "mọi trận (64)"][["model", "trained_on", "auc_roc", "auc_pr", "brier", "ece", "threshold", "precision", "recall", "f1"]]
    print("\n=== Dự đoán possession → sút trên World Cup 2022 (64 trận, %d đồ thị, tỉ lệ dương %.3f) ===" % (len(y), y.mean()))
    print(show.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print("\nKhoảng tin cậy 95% bootstrap theo trận:")
    print(pd.DataFrame(ci).drop(columns=["n_boot", "n_clusters"]).to_string(index=False, float_format=lambda v: f"{v:.3f}"))


# --------------------------------------------------------------------------- #
# C + D. Shapley trên mọi pha bóng
# --------------------------------------------------------------------------- #
def explainer_node_scores(edge: pd.DataFrame) -> dict:
    """(match_id, possession) → {player_id: Σ w_e các cạnh gắn với cầu thủ}; vòng lặp tự thân chỉ tính một lần (như bước 12)."""
    a = edge[["match_id", "possession", "src_player_id", "w_e"]].rename(columns={"src_player_id": "player_id"})
    b = edge.loc[edge.src_player_id != edge.dst_player_id, ["match_id", "possession", "dst_player_id", "w_e"]]
    s = pd.concat([a, b.rename(columns={"dst_player_id": "player_id"})]).groupby(["match_id", "possession", "player_id"])["w_e"].sum()
    out: dict = {}
    for (m, p, pid), w in s.items():
        out.setdefault((int(m), int(p)), {})[int(pid)] = float(w)
    return out


def summarise_deletion(per_graph: pd.DataFrame, methods: list[str]) -> pd.DataFrame:
    rows = []
    subsets = (("mọi pha bóng của 64 trận", per_graph), ("pha bóng có ŷ ≥ 0,5", per_graph[per_graph.y_hat >= 0.5]),
               ("pha bóng thực sự có sút", per_graph[per_graph.y == 1]), ("phần test của World Cup (như bước 12)", per_graph[per_graph.split == "test"]))
    for subset, d0 in subsets:
        for k, d in d0.groupby("k"):
            for meth in methods:
                diff = d[meth] - d["random"]
                rows.append({"subset": subset, "k": int(k), "method": meth, "n_graphs": len(d), "mean_drop": d[meth].mean(),
                             "mean_drop_minus_random": diff.mean(), "frac_ge_random": float((diff >= -1e-12).mean()),
                             "share_of_max": float(d[meth].sum() / d["oracle"].sum()) if d["oracle"].sum() else np.nan})
    return pd.DataFrame(rows)


def stage_shapley(args, cfg_t, cfg_s, fdir: Path) -> None:
    proc_t, out_t, out_s = resolve(cfg_t, "data.processed_dir"), resolve(cfg_t, "outputs_dir"), resolve(cfg_s, "outputs_dir")
    sel = json.loads((out_s / "shapley" / "selection.json").read_text(encoding="utf-8"))["selected"]
    mode = "mean" if sel.startswith("shap_mean") else "remove"
    model, norm, _ = load_model(out_s / "models" / "gat_seed42.pt")
    graphs = load_graphs(proc_t)
    torch.set_grad_enabled(False)
    log.info("%d đồ thị, hàm giá trị '%s' (đã chọn trên val Euro)", len(graphs), mode)

    edge = pd.read_parquet(out_t / "explanations" / "edge_importance_gat.parquet")
    node_w = explainer_node_scores(edge)
    vs, offs, rows, dele, gaps, t0 = [], [0], [], [], [], time.time()
    for i, g in enumerate(graphs):
        v = coalition_values(model, norm, g, mode=mode)
        phi = shapley_from_values(v)
        n = len(phi)
        full = (1 << n) - 1
        key = (int(g.match_id), int(g.possession))
        pids = g.player_ids.tolist()
        gaps.append(efficiency_gap(phi, v))
        vs.append(v); offs.append(offs[-1] + len(v))
        loo = np.array([v[full] - v[full & ~(1 << j)] for j in range(n)])
        solo = np.array([v[1 << j] - v[0] for j in range(n)])
        for j, p in enumerate(pids):
            rows.append((key[0], key[1], int(p), float(phi[j]), float(loo[j]), float(solo[j]), float(v[1 << j]), n, float(v[full]), float(v[0])))
        w = node_w.get(key, {})
        scores = {"shapley": phi, "gnnexplainer": np.array([w.get(int(p), 0.0) for p in pids]), "solo": solo}
        for k in (1, 2):
            if n >= k + 2:                                    # sau khi bỏ k người phải còn ≥ 2 cầu thủ (như bước 12)
                dele.append({"match_id": key[0], "possession": key[1], "split": g.split, "y": float(g.y.view(-1)[0]),
                             "n_players": n, "k": k, "y_hat": float(v[full]), **deletion_drops(v, scores, k)})
        if (i + 1) % 1000 == 0:
            log.info("%d/%d đồ thị, %.0f s", i + 1, len(graphs), time.time() - t0)

    np.savez_compressed(fdir / f"v_tables_{mode}.npz", v=np.concatenate(vs), offsets=np.asarray(offs, dtype=np.int64),
                        match_id=np.array([int(g.match_id) for g in graphs]), possession=np.array([int(g.possession) for g in graphs]),
                        n_players=np.array([int(g.x.size(0)) for g in graphs]))
    df = pd.DataFrame(rows, columns=["match_id", "possession", "player_id", "phi", "leave_one_out", "solo", "v_single", "n_players", "y_hat", "v_empty"])
    df.to_parquet(fdir / "player_possession_scores.parquet", index=False)

    checks = [check("sai lệch tính hiệu quả lớn nhất |Σφ − (ŷ − v(∅))|", float(np.max(gaps)), 1e-9, f"{len(graphs)} pha bóng")]
    old = pd.read_parquet(out_t / "shapley" / f"player_shapley_{mode}.parquet")
    m = df.merge(old, on=["match_id", "possession", "player_id"], suffixes=("", "_old"))
    checks.append(check("số dòng (pha bóng, cầu thủ) khớp bước 11", len(m) - len(old), 0, f"{len(old)} dòng"))
    for c in ("phi", "v_single", "v_empty", "y_hat"):
        checks.append(check(f"{c} chạy lại so với bước 11", float((m[c] - m[f"{c}_old"]).abs().max()), 1e-9))
    marg = pd.read_parquet(out_t / "shapley" / "player_marginals.parquet")
    m = df.merge(marg, on=["match_id", "possession", "player_id"], suffixes=("", "_old"))
    for c in ("leave_one_out", "solo"):
        checks.append(check(f"{c} chạy lại so với bước 15", float((m[c] - m[f"{c}_old"]).abs().max()), 1e-9))
    yh = pd.read_csv(fdir / "predictions.csv")[PKEY + ["gat_42"]] if (fdir / "predictions.csv").exists() else None
    if yh is not None:
        m = df.drop_duplicates(PKEY).merge(yh, on=PKEY)
        checks.append(check("v(N) của bảng nhóm con so với ŷ của mục B", float((m.y_hat - m.gat_42).abs().max()), 1e-6))

    per_graph = pd.DataFrame(dele)
    per_graph.to_csv(fdir / "deletion_all_per_graph.csv", index=False)
    methods = ["shapley", "gnnexplainer", "solo", "random", "oracle", "least_shapley", "least_gnnexplainer"]
    summ = summarise_deletion(per_graph, methods)
    summ.to_csv(fdir / "deletion_all.csv", index=False)
    old = pd.read_csv(out_t / "shapley" / "deletion_test.csv")
    old = old[(old.subset == "mọi possession test") & (old.value_fn == mode)].set_index(["k", "method"])["mean_drop"]
    new = summ[summ.subset.str.startswith("phần test")].set_index(["k", "method"])["mean_drop"]
    for k in (1, 2):
        for a, b in (("shapley", f"shapley_{mode}"), ("gnnexplainer", "gnnexplainer"), ("random", "random"), ("oracle", "oracle")):
            checks.append(check(f"xoá {k} cầu thủ theo {a}: phần test so với bước 12", float(new[(k, a)] - old[(k, b)]), 1e-9))
    write_json(fdir / "checks_shapley.json", checks)
    info = {"value_function": mode, "selected_variant": sel, "n_graphs": len(graphs), "n_coalitions": int(offs[-1]),
            "max_efficiency_gap": float(np.max(gaps)), "seconds": time.time() - t0,
            "mean_v_full": float(df.drop_duplicates(PKEY).y_hat.mean()), "mean_v_empty": float(df.drop_duplicates(PKEY).v_empty.mean())}
    write_json(fdir / "shapley_info.json", info)
    print("\n=== Phép thử xoá cầu thủ trên mọi pha bóng (mức giảm ŷ trung bình) ===")
    print(summ[summ.method.isin(["shapley", "gnnexplainer", "random", "oracle"])].pivot_table(index=["subset", "k"], columns="method", values="mean_drop")
          .to_string(float_format=lambda v: f"{v:.4f}"))


# --------------------------------------------------------------------------- #
# E. GNNExplainer
# --------------------------------------------------------------------------- #
def stage_explainer(args, cfg_t, cfg_s, fdir: Path) -> None:
    proc_t, out_t, out_s = resolve(cfg_t, "data.processed_dir"), resolve(cfg_t, "outputs_dir"), resolve(cfg_s, "outputs_dir")
    model, norm, _ = load_model(out_s / "models" / "gat_seed42.pt")
    graphs_raw = load_graphs(proc_t)
    graphs = [apply_norm(g, norm) for g in graphs_raw]
    topk = float(cfg_s["explain"]["fidelity_topk"])
    edge = pd.read_parquet(out_t / "explanations" / "edge_importance_gat.parquet")
    grp = {k: g["w_e"].to_numpy() for k, g in edge.groupby(PKEY, sort=False)}
    checks, rows, t0 = [], [], time.time()
    for i, (g, gr) in enumerate(zip(graphs, graphs_raw)):
        w = grp[(int(gr.match_id), int(gr.possession))]
        assert len(w) == g.edge_index.size(1), "số cạnh trong edge_importance không khớp đồ thị"
        mask = torch.tensor(w, dtype=torch.float32)
        r = fidelity(model, g, mask, topk)
        r.update(random_fidelity(model, g, topk, samples=3, seed=i))
        r.update(match_id=int(gr.match_id), possession=int(gr.possession), y=float(gr.y.view(-1)[0]), split=gr.split)
        rows.append(r)
        if (i + 1) % 2000 == 0:
            log.info("fidelity %d/%d, %.0f s", i + 1, len(graphs), time.time() - t0)
    fid = pd.DataFrame(rows)
    fid.to_csv(fdir / "explainer_fidelity_per_graph.csv", index=False)
    met = []
    for sname, d in (("mọi pha bóng của 64 trận", fid), ("pha bóng thực sự có sút", fid[fid.y == 1]), ("pha bóng có ≥ 4 đường chuyền khác nhau", fid[fid.n_edges >= 4])):
        for c in ("fidelity_plus", "fidelity_plus_random", "fidelity_minus", "fidelity_minus_random", "sparsity"):
            met.append({"subset": sname, "metric": c, "mean": d[c].mean(), "std": d[c].std(ddof=0), "n": len(d)})
        from scipy.stats import wilcoxon
        for a, b, alt in (("fidelity_plus", "fidelity_plus_random", "greater"), ("fidelity_minus", "fidelity_minus_random", "less")):
            diff = d[a] - d[b]
            p = float(wilcoxon(diff, alternative=alt).pvalue) if (diff != 0).any() else 1.0
            met.append({"subset": sname, "metric": f"{a}_minus_random", "mean": diff.mean(), "std": diff.std(ddof=0), "n": len(d), "wilcoxon_p": p})
    met = pd.DataFrame(met)
    met.to_csv(fdir / "explainer_metrics.csv", index=False)

    # lặp lại: chạy lại vài lô đầu của phần 0/3 với cùng seed, so với mask thô đã lưu
    info_p = out_s / "explanations" / "run_info_gat.json"
    info = json.load(open(info_p, encoding="utf-8"))
    part_p = out_t / "explanations" / "parts_gat_0of3.pt"
    repro = {"available": part_p.exists(), "epochs": info["epochs"], "lr": info["lr"], "edge_size": info["edge_size"]}
    if part_p.exists() and args.repro_batches > 0:
        stored = torch.load(part_p, weights_only=False)["masks"]
        idx = list(range(0, len(graphs), 3))[: 64 * args.repro_batches]
        explainer = build_explainer(model, epochs=info["epochs"], lr=info["lr"], edge_size=info["edge_size"])
        t1 = time.time()
        with torch.enable_grad():
            masks, yh = explain_batch(explainer, [graphs[i] for i in idx], 64, seed=cfg_t["seed"])     # phần 0 dùng seed + 1000·0
        from scipy.stats import spearmanr
        diffs, rhos = [], []
        for i, m in zip(idx, masks):
            old_m, _ = stored[(int(graphs_raw[i].match_id), int(graphs_raw[i].possession))]
            diffs.append(float((m - old_m).abs().max()) if m.numel() else 0.0)
            if m.numel() >= 3 and m.std() > 0 and old_m.std() > 0:
                rhos.append(float(spearmanr(m.numpy(), old_m.numpy()).correlation))
        repro.update(n_graphs=len(idx), seconds=time.time() - t1, max_abs_mask_diff=float(np.max(diffs)),
                     share_identical=float(np.mean(np.array(diffs) < 1e-6)), mean_spearman=float(np.mean(rhos)) if rhos else float("nan"))
        checks.append(check("mask GNNExplainer chạy lại (cùng seed) so với mask đã lưu", repro["max_abs_mask_diff"], 1e-4, f"{len(idx)} pha bóng"))
    write_json(fdir / "explainer_repro.json", repro)
    write_json(fdir / "checks_explainer.json", checks)
    print("\n=== GNNExplainer trên World Cup 2022 (top %.0f%% cạnh) ===" % (100 * topk))
    print(met.to_string(index=False, float_format=lambda v: f"{v:.4g}"))
    print("\nLặp lại:", json.dumps(repro, ensure_ascii=False))


# --------------------------------------------------------------------------- #
def stage_report(args, cfg_t, cfg_s, fdir: Path) -> None:
    checks = []
    for part in ("predict", "shapley", "explainer"):
        p = fdir / f"checks_{part}.json"
        if p.exists():
            checks += [dict(c, stage=part) for c in json.loads(p.read_text(encoding="utf-8"))]
    n_ok = sum(c["passed"] for c in checks)
    write_json(fdir / "summary.json", {"n_checks": len(checks), "n_passed": n_ok, "all_passed": n_ok == len(checks), "checks": checks})
    print(f"\n=== Đối chiếu với kết quả đã lưu: {n_ok}/{len(checks)} đạt ===")
    for c in checks:
        print(f"  [{'ĐẠT ' if c['passed'] else 'LỆCH'}] {c['check']}: {c['value']:.3g}  {c['detail']}")
    print(f"\nKết quả lưu tại {fdir}")
    if n_ok != len(checks):
        raise SystemExit(1)


if __name__ == "__main__":
    args = parse_args()
    cfg_t, cfg_s = load_config(args.config), load_config(args.source_config)
    set_seed(cfg_t["seed"])
    fdir = resolve(cfg_t, "outputs_dir") / "full_test"
    fdir.mkdir(parents=True, exist_ok=True)
    stages = ["predict", "shapley", "explainer", "report"] if args.stage == "all" else [args.stage]
    for s in stages:
        log.info("===== giai đoạn: %s =====", s)
        {"predict": stage_predict, "shapley": stage_shapley, "explainer": stage_explainer, "report": stage_report}[s](args, cfg_t, cfg_s, fdir)
