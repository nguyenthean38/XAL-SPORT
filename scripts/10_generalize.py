"""Bước 10: kiểm tra tổng quát hoá trên giải thứ hai (FIFA World Cup 2022) – tập test NGOÀI.

Mọi thành phần học được đều lấy từ Euro 2024 và KHÔNG tinh chỉnh lại:
  * mô hình GNN (GAT/GCN seed 42 của Euro) → dự đoán possession → sút trên toàn bộ WC 2022;
  * siêu tham số GNNExplainer (lr, epochs, edge_size) đã dò trên val Euro;
  * α* của Hybrid Centrality chọn trên val Euro.
Chỉ centrality (Bước 1) và các baseline xT/VAEP-lite được tính nội bộ trên WC (chúng không có tham số
chuyển giao – xT/VAEP được fit lại trên train WC, ghi rõ trong bảng).

Dùng: python -X utf8 scripts/10_generalize.py [config_wc2022.yaml] [--source-config config.yaml] [--arch gat]
Đầu ra: outputs/wc2022/generalization.csv, generalization_hc.csv, explanations/edge_importance_{arch}.parquet
"""
import argparse
import json
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import average_precision_score, roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve, set_seed  # noqa: E402
from xai_football.data.possessions import player_match_minutes  # noqa: E402
from xai_football.explain.gnn_explainer import build_explainer, edges_to_rows, explain_batch, rows_to_frame  # noqa: E402
from xai_football.hybrid import assemble, hybrid_centrality, mean_spearman, xai_scores  # noqa: E402
from xai_football.models.gnn import apply_norm, load_model, predict_graphs  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("generalize")


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default="config_wc2022.yaml")
    ap.add_argument("--source-config", default=None, help="config của giải nguồn (mặc định config.yaml)")
    ap.add_argument("--arch", default="gat", choices=["gat", "gcn"])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--reuse-masks", action="store_true", help="dùng lại edge_importance đã có thay vì giải thích lại")
    ap.add_argument("--part", default=None, help="K/N: chỉ giải thích phần K rồi lưu parts_{arch}_KofN.pt và thoát")
    ap.add_argument("--from-parts", type=int, default=None, help="N: ghép N phần đã có rồi tiếp tục")
    return ap.parse_args()


def load_graphs(proc: Path):
    out = []
    for s in ("train", "val", "test"):
        p = proc / "graphs" / f"{s}.pt"
        if p.exists():
            gs = torch.load(p, weights_only=False)
            for g in gs:
                g.split = s
            out.extend(gs)
    return out


def metrics(y, p):
    return {"auc_roc": roc_auc_score(y, p), "auc_pr": average_precision_score(y, p), "n": int(len(y)),
            "pos_rate": float(np.mean(y))}


if __name__ == "__main__":
    args = parse_args()
    cfg_t = load_config(args.config)                       # giải đích (WC 2022)
    cfg_s = load_config(args.source_config)                # giải nguồn (Euro 2024)
    set_seed(cfg_t["seed"])
    proc_t, out_t = resolve(cfg_t, "data.processed_dir"), resolve(cfg_t, "outputs_dir")
    out_s = resolve(cfg_s, "outputs_dir")
    (out_t / "explanations").mkdir(parents=True, exist_ok=True)
    name_t = cfg_t["data"]["competitions"][0].get("name", "target")
    name_s = cfg_s["data"]["competitions"][0].get("name", "source")

    graphs_raw = load_graphs(proc_t)
    if not graphs_raw:
        raise SystemExit(f"Chưa có đồ thị trong {proc_t}/graphs – chạy scripts/05_build_graphs.py {args.config} trước.")
    log.info("%d đồ thị %s", len(graphs_raw), name_t)
    y = np.array([float(g.y.view(-1)[0]) for g in graphs_raw])
    keys = pd.DataFrame({"match_id": [int(g.match_id) for g in graphs_raw], "possession": [int(g.possession) for g in graphs_raw],
                         "split": [g.split for g in graphs_raw], "y": y})

    # ---------------- 1. dự đoán bằng mô hình nguồn (không fine-tune) ----------------
    rows = []
    for arch in ("gat", "gcn"):
        for seed in (42, 43, 44):
            ck = out_s / "models" / f"{arch}_seed{seed}.pt"
            if not ck.exists():
                continue
            model, norm, hp = load_model(ck)
            p = predict_graphs(model, graphs_raw, norm)
            m = metrics(y, p)
            m.update(model=arch.upper(), seed=seed, source=f"huấn luyện trên {name_s}, không tinh chỉnh", subset="toàn bộ")
            rows.append(m)
            if seed == args.seed:
                keys[f"y_hat_{arch}"] = p
    pred = pd.DataFrame(rows)
    # baseline nội bộ trên cùng tập possession có đồ thị
    xt = pd.read_csv(out_t / "xt_possession_scores.csv")[["match_id", "possession", "xt_max"]]
    vaep_p = out_t / "vaep_possession_scores.csv"
    base = keys.merge(xt, on=["match_id", "possession"], how="left")
    if vaep_p.exists():
        base = base.merge(pd.read_csv(vaep_p)[["match_id", "possession", "vaep_sum"]], on=["match_id", "possession"], how="left")
    for col, nm in (("xt_max", "xT"), ("vaep_sum", "VAEP-lite")):
        if col in base and base[col].notna().all():
            m = metrics(base["y"], base[col])
            m.update(model=nm, seed=np.nan, source=f"fit nội bộ trên train {name_t}", subset="toàn bộ")
            rows.append(m)
    pred = pd.DataFrame(rows)
    # tóm tắt mean ± std theo mô hình
    summ = (pred.groupby(["model", "source"]).agg(auc_roc_mean=("auc_roc", "mean"), auc_roc_std=("auc_roc", "std"),
            auc_pr_mean=("auc_pr", "mean"), auc_pr_std=("auc_pr", "std"), n=("n", "first")).reset_index())
    pred.to_csv(out_t / "generalization_predictions_detail.csv", index=False)
    summ.to_csv(out_t / "generalization.csv", index=False)
    keys.to_csv(out_t / "generalization_yhat.csv", index=False)
    print(f"\n=== Tổng quát hoá: dự đoán possession → sút trên {name_t} ({len(y)} đồ thị, tỉ lệ dương {y.mean():.3f}) ===")
    print(summ.to_string(index=False, float_format=lambda v: f"{v:.3f}"))

    # ---------------- 2. giải thích bằng siêu tham số đã dò trên nguồn ----------------
    info_p = out_s / "explanations" / f"run_info_{args.arch}.json"
    info = json.load(open(info_p, encoding="utf-8")) if info_p.exists() else {}
    epochs, lr, edge_size = info.get("epochs", cfg_s["explain"]["epochs"]), info.get("lr", cfg_s["explain"]["lr"]), info.get("edge_size", 0.005)
    model, norm, hp = load_model(out_s / "models" / f"{args.arch}_seed{args.seed}.pt")
    graphs = [apply_norm(g, norm) for g in graphs_raw]
    explainer = build_explainer(model, epochs=epochs, lr=lr, edge_size=edge_size)
    edge_path = out_t / "explanations" / f"edge_importance_{args.arch}.parquet"
    t0 = time.time()
    if args.part:
        k, n = (int(v) for v in args.part.split("/"))
        idx = list(range(k, len(graphs), n))
        m_part, y_part = explain_batch(explainer, [graphs[i] for i in idx], args.batch_size, seed=cfg_t["seed"] + 1000 * k)
        part = {(int(graphs_raw[i].match_id), int(graphs_raw[i].possession)): (m, yh) for i, m, yh in zip(idx, m_part, y_part)}
        torch.save({"masks": part, "seconds": time.time() - t0}, out_t / "explanations" / f"parts_{args.arch}_{k}of{n}.pt")
        log.info("Phần %d/%d: %d đồ thị, %.0fs", k, n, len(idx), time.time() - t0)
        raise SystemExit(0)
    if args.from_parts:
        n = args.from_parts
        allm, secs = {}, 0.0
        for k in range(n):
            d = torch.load(out_t / "explanations" / f"parts_{args.arch}_{k}of{n}.pt", weights_only=False)
            allm.update(d["masks"]); secs += d["seconds"]
        rows = []
        for g_raw in graphs_raw:
            m, yh = allm[(int(g_raw.match_id), int(g_raw.possession))]
            rows.extend(edges_to_rows(g_raw, m, yh))
        edge_df = rows_to_frame(rows)
        edge_df.to_parquet(edge_path, index=False)
        log.info("Ghép %d phần: %d possession, tổng %.0fs giải thích (epochs=%d, lr=%.3f, edge_size=%.3f)", n, len(graphs_raw), secs, epochs, lr, edge_size)
    elif args.reuse_masks and edge_path.exists():
        edge_df = pd.read_parquet(edge_path)
        assert edge_df.groupby(["match_id", "possession"]).ngroups == len(graphs), "parquet không khớp số đồ thị"
        log.info("Dùng lại mask đã lưu %s (cùng mô hình và tham số explainer)", edge_path)
    else:
        masks, y_hats = explain_batch(explainer, graphs, args.batch_size, seed=cfg_t["seed"])
        rows = []
        for g_raw, m, yh in zip(graphs_raw, masks, y_hats):
            rows.extend(edges_to_rows(g_raw, m, yh))
        edge_df = rows_to_frame(rows)
        edge_df.to_parquet(edge_path, index=False)
        log.info("Giải thích %d possession trong %.0fs (epochs=%d, lr=%.3f, edge_size=%.3f)", len(graphs), time.time() - t0, epochs, lr, edge_size)

    # ---------------- 3. Hybrid Centrality với α* của nguồn ----------------
    hcfg = cfg_s["hybrid"]
    c_col = f"{hcfg['centrality']}_norm"
    alpha_tab = pd.read_csv(out_s / "hc_alpha_search.csv")
    best = alpha_tab["rho_val_mean"].max()
    cands = alpha_tab[np.isclose(alpha_tab["rho_val_mean"], best)]["alpha"].to_numpy()
    alpha_star = float(cands[np.argmin(np.abs(cands - 0.5))])
    events = pd.read_parquet(proc_t / "events.parquet")
    cent = pd.read_csv(out_t / "centrality_player_match.csv")
    df = assemble(cent, xai_scores(edge_df), player_match_minutes(events), c_col=c_col,
                  min_minutes=float(hcfg.get("min_minutes_player", 0)))
    df["hc"] = hybrid_centrality(df["c_norm"], df["xai_norm"], alpha_star)
    vaep_pm = out_t / "vaep_player_match.csv"
    if vaep_pm.exists():
        v = pd.read_csv(vaep_pm)[["match_id", "team", "player_id", "vaep_contrib"]]
        v["player_id"] = v["player_id"].astype("int64")
        df = df.merge(v, on=["match_id", "team", "player_id"], how="left").fillna({"vaep_contrib": 0.0})
    # α tối ưu hậu nghiệm trên WC (chỉ để tham khảo mức "trần")
    grid = np.round(np.arange(0, 1.0001, float(hcfg.get("alpha_grid_step", 0.05))), 4)
    curve = [(a, mean_spearman(df.assign(hc=hybrid_centrality(df.c_norm, df.xai_norm, a)), "hc", "xg_xa")[0]) for a in grid]
    a_post, rho_post = max(curve, key=lambda t: t[1])
    rows = []
    for name, col in [(f"Hybrid Centrality (α* = {alpha_star:.2f} từ {name_s})", "hc"), ("PageRank thuần (α = 1)", "c_norm"),
                      ("XAI thuần (α = 0)", "xai_norm"), ("Đóng góp xT (nội bộ)", "xt_contrib"), ("Đóng góp VAEP-lite (nội bộ)", "vaep_contrib")]:
        if col not in df:
            continue
        m, s, n = mean_spearman(df, col, "xg_xa")
        rows.append({"method": name, "rho_mean": m, "rho_std": s, "n_team_matches": n})
    rows.append({"method": f"HC với α tối ưu hậu nghiệm trên {name_t} (α = {a_post:.2f}, tham khảo)", "rho_mean": rho_post,
                 "rho_std": np.nan, "n_team_matches": rows[0]["n_team_matches"]})
    hc_tab = pd.DataFrame(rows)
    hc_tab.to_csv(out_t / "generalization_hc.csv", index=False)
    df.to_csv(out_t / "hc_player_match.csv", index=False)
    pd.DataFrame(curve, columns=["alpha", "rho_mean"]).to_csv(out_t / "hc_alpha_curve_target.csv", index=False)
    print(f"\n=== Hybrid Centrality trên {name_t} (α* = {alpha_star:.2f} lấy từ {name_s}; lọc ≥ {hcfg.get('min_minutes_player', 0)} phút) ===")
    print(hc_tab.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    bypos = df.groupby("position_group")[["c_norm", "xai_norm", "hc", "xg_xa"]].mean().reindex(["GK", "DEF", "MID", "FWD"])
    bypos.to_csv(out_t / "hc_by_position.csv")
    print("\nTheo nhóm vị trí:")
    print(bypos.to_string(float_format=lambda v: f"{v:.3f}"))
    print(f"\nKết quả lưu tại {out_t}")
