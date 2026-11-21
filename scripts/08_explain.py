"""Bước 8: giải thích mô hình GNN bằng GNNExplainer và đánh giá chất lượng giải thích.

Với mô hình đã huấn luyện (mặc định GAT seed 42, đổi bằng ``--arch gcn``):
  1. (tuỳ chọn ``--tune``) dò siêu tham số của GNNExplainer (lr, epochs) trên một mẫu đồ thị **val**
     theo tiêu chí fidelity+ − fidelity− (không nhìn test) → ``outputs/explanation_tuning_{arch}.csv``.
  2. Giải thích MỌI possession của cả 3 split (Hybrid Centrality cần đủ trận), theo lô:
     ``outputs/explanations/edge_importance_{arch}.parquet``: match_id, possession, team, split,
     src_player_id, dst_player_id, w_e (tổng = 1 mỗi possession), y, y_hat.
  3. Độ đo trên **test**: fidelity+, fidelity−, sparsity (top-k), stability (nhiễu đặc trưng) so với
     baseline mask ngẫu nhiên → ``outputs/explanation_metrics_{arch}.csv``.
  4. Hình minh hoạ possession dẫn đến bàn thắng → ``outputs/explanations/example_*.png``.

Dùng: python -X utf8 scripts/08_explain.py [config.yaml] [--arch gat] [--seed 42] [--tune]
      [--epochs N] [--lr X] [--splits train,val,test] [--stability-graphs 300]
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve, set_seed  # noqa: E402
from xai_football.data.extract import load_lineups  # noqa: E402
from xai_football.explain.gnn_explainer import (  # noqa: E402
    build_explainer, edges_to_rows, explain_batch, plot_explanation, rows_to_frame)
from xai_football.explain.metrics import fidelity, mask_similarity, random_fidelity  # noqa: E402
from xai_football.graphs.possession_graph import NODE_FEATURES  # noqa: E402
from xai_football.models.gnn import apply_norm, load_model  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("explain")


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default=None)
    ap.add_argument("--arch", default="gat", choices=["gat", "gcn"])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--tune", action="store_true", help="dò lr/epochs của GNNExplainer trên val")
    ap.add_argument("--epochs", type=int, default=None, help="ghi đè explain.epochs")
    ap.add_argument("--lr", type=float, default=None, help="ghi đè explain.lr")
    ap.add_argument("--edge-size", type=float, default=None, help="hệ số phạt kích thước mask (PyG mặc định 0.005)")
    ap.add_argument("--splits", default="train,val,test")
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--stability-graphs", type=int, default=300)
    ap.add_argument("--tune-graphs", type=int, default=256)
    ap.add_argument("--n-examples", type=int, default=3)
    ap.add_argument("--reuse-masks", action="store_true", help="không giải thích lại, chỉ tính độ đo từ parquet đã có")
    ap.add_argument("--tune-only", action="store_true", help="chỉ dò siêu tham số rồi thoát")
    ap.add_argument("--use-tuning", action="store_true", help="lấy lr/epochs/edge_size tốt nhất từ explanation_tuning_{arch}.csv")
    ap.add_argument("--part", default=None, help="K/N: chỉ giải thích đồ thị thứ K, K+N, … rồi lưu parts_{arch}_KofN.pt và thoát")
    ap.add_argument("--from-parts", type=int, default=None, help="N: ghép N file parts đã có thành parquet rồi tính độ đo")
    return ap.parse_args()


def load_graphs(proc: Path, splits: list[str]):
    out = []
    for s in splits:
        gs = torch.load(proc / "graphs" / f"{s}.pt", weights_only=False)
        for g in gs:
            g.split = s
        out.extend(gs)
    return out


def fidelity_table(model, graphs, masks, topk, with_random=True, seed=0):
    rows = []
    for i, (g, m) in enumerate(zip(graphs, masks)):
        r = fidelity(model, g, m, topk)
        if with_random:
            r.update(random_fidelity(model, g, topk, samples=3, seed=seed + i))
        r["y"] = float(g.y.view(-1)[0])
        rows.append(r)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    args = parse_args()
    cfg = load_config(args.config)
    set_seed(cfg["seed"])
    proc, out, raw = resolve(cfg, "data.processed_dir"), resolve(cfg, "outputs_dir"), resolve(cfg, "data.raw_dir")
    ex_dir = out / "explanations"
    ex_dir.mkdir(parents=True, exist_ok=True)
    ecfg = cfg["explain"]
    topk = ecfg["fidelity_topk"]
    if ecfg.get("algorithm", "gnnexplainer") != "gnnexplainer":
        log.warning("explain.algorithm=%s chưa hỗ trợ, dùng gnnexplainer", ecfg["algorithm"])

    ckpt = out / "models" / f"{args.arch}_seed{args.seed}.pt"
    model, norm, hp = load_model(ckpt)
    log.info("Nạp mô hình %s (threshold=%.3f)", ckpt, hp["threshold"])
    splits = [s.strip() for s in args.splits.split(",") if s.strip()]
    graphs_raw = load_graphs(proc, splits)
    graphs = [apply_norm(g, norm) for g in graphs_raw]
    split_arr = np.array([g.split for g in graphs_raw])
    log.info("%d đồ thị (%s)", len(graphs), ", ".join(splits))

    # ---------------- 1. dò siêu tham số GNNExplainer trên val ----------------
    epochs, lr = args.epochs or ecfg["epochs"], args.lr or ecfg["lr"]
    edge_size = args.edge_size if args.edge_size is not None else float(ecfg.get("edge_size", 0.005))
    if args.tune:
        val_idx = np.where(split_arr == "val")[0]
        if len(val_idx) == 0:
            raise SystemExit("--tune cần split val trong --splits")
        rng = np.random.default_rng(cfg["seed"])
        sub = rng.choice(val_idx, size=min(args.tune_graphs, len(val_idx)), replace=False)
        gsub = [graphs[i] for i in sub]
        rows = []
        for lr_c in (0.01, 0.05):
            for ep_c in (100, 300):
                for es_c in (0.005, 0.05):
                    t = time.time()
                    ex = build_explainer(model, epochs=ep_c, lr=lr_c, edge_size=es_c)
                    masks, _ = explain_batch(ex, gsub, args.batch_size, seed=cfg["seed"])
                    ft = fidelity_table(model, gsub, masks, topk, with_random=False)
                    spread = float(np.mean([m.std().item() for m in masks if m.numel() > 1]))
                    rows.append({"lr": lr_c, "epochs": ep_c, "edge_size": es_c,
                                 "fidelity_plus": ft.fidelity_plus.mean(), "fidelity_minus": ft.fidelity_minus.mean(),
                                 "sparsity": ft.sparsity.mean(), "mask_std": spread,
                                 "score": ft.fidelity_plus.mean() - ft.fidelity_minus.mean(), "seconds": time.time() - t})
                    log.info("  tune lr=%.2f epochs=%d edge_size=%.3f: fid+=%.4f fid−=%.4f score=%.4f (%.0fs)",
                             lr_c, ep_c, es_c, rows[-1]["fidelity_plus"], rows[-1]["fidelity_minus"],
                             rows[-1]["score"], rows[-1]["seconds"])
        tune = pd.DataFrame(rows).sort_values("score", ascending=False)
        tune.to_csv(out / f"explanation_tuning_{args.arch}.csv", index=False)
        best = tune.iloc[0]
        epochs, lr, edge_size = int(best.epochs), float(best.lr), float(best.edge_size)
        print(f"\n=== Dò siêu tham số GNNExplainer trên {len(gsub)} đồ thị val – chọn lr={lr}, epochs={epochs}, "
              f"edge_size={edge_size} ===")
        print(tune.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
        if args.tune_only:
            raise SystemExit(0)
    if args.use_tuning:
        tune = pd.read_csv(out / f"explanation_tuning_{args.arch}.csv").sort_values("score", ascending=False)
        best = tune.iloc[0]
        epochs, lr, edge_size = int(best.epochs), float(best.lr), float(best.edge_size)
        log.info("Dùng siêu tham số đã dò: lr=%.3f epochs=%d edge_size=%.3f", lr, epochs, edge_size)

    explainer = build_explainer(model, epochs=epochs, lr=lr, edge_size=edge_size)

    # ---------------- 2. giải thích toàn bộ ----------------
    edge_path = ex_dir / f"edge_importance_{args.arch}.parquet"
    t0 = time.time()
    if args.part:
        k, n = (int(v) for v in args.part.split("/"))
        idx = list(range(k, len(graphs), n))
        m_part, y_part = explain_batch(explainer, [graphs[i] for i in idx], args.batch_size, seed=cfg["seed"] + 1000 * k)
        part = {(int(graphs_raw[i].match_id), int(graphs_raw[i].possession)): (m, yh) for i, m, yh in zip(idx, m_part, y_part)}
        torch.save({"masks": part, "seconds": time.time() - t0, "epochs": epochs, "lr": lr, "edge_size": edge_size},
                   ex_dir / f"parts_{args.arch}_{k}of{n}.pt")
        log.info("Phần %d/%d: %d đồ thị, %.0fs → parts_%s_%dof%d.pt", k, n, len(idx), time.time() - t0, args.arch, k, n)
        raise SystemExit(0)
    if args.from_parts:
        n = args.from_parts
        allm, t_explain = {}, 0.0
        for k in range(n):
            d = torch.load(ex_dir / f"parts_{args.arch}_{k}of{n}.pt", weights_only=False)
            allm.update(d["masks"]); t_explain += d["seconds"]
            epochs, lr, edge_size = d["epochs"], d["lr"], d["edge_size"]
        masks, y_hats = [], []
        for g_raw in graphs_raw:
            m, yh = allm[(int(g_raw.match_id), int(g_raw.possession))]
            masks.append(m); y_hats.append(yh)
        rows = []
        for g_raw, m, yh in zip(graphs_raw, masks, y_hats):
            rows.extend(edges_to_rows(g_raw, m, yh))
        edge_df = rows_to_frame(rows)
        edge_df.to_parquet(edge_path, index=False)
        explainer = build_explainer(model, epochs=epochs, lr=lr, edge_size=edge_size)
        log.info("Ghép %d phần (%d possession, tổng %.0fs giải thích)", n, len(masks), t_explain)
    elif args.reuse_masks and edge_path.exists():
        # dùng lại mask đã lưu (w_e chuẩn hoá tổng = 1; thứ tự dòng = thứ tự cạnh trong đồ thị) – chỉ tính độ đo
        edge_df = pd.read_parquet(edge_path)
        grp = {k: g for k, g in edge_df.groupby(["match_id", "possession"], sort=False)}
        masks, y_hats = [], []
        for g_raw in graphs_raw:
            g = grp[(int(g_raw.match_id), int(g_raw.possession))]
            assert len(g) == g_raw.edge_index.size(1), "số cạnh trong parquet không khớp đồ thị"
            masks.append(torch.tensor(g["w_e"].to_numpy(), dtype=torch.float32))
            y_hats.append(float(g["y_hat"].iloc[0]))
        t_explain = float("nan")
        log.info("Dùng lại mask từ %s (%d possession)", edge_path, len(masks))
    else:
        masks, y_hats = explain_batch(explainer, graphs, args.batch_size, seed=cfg["seed"])
        rows = []
        for g_raw, m, yh in zip(graphs_raw, masks, y_hats):
            rows.extend(edges_to_rows(g_raw, m, yh))
        edge_df = rows_to_frame(rows)
        edge_df.to_parquet(edge_path, index=False)
        t_explain = time.time() - t0
    chk = edge_df.groupby(["match_id", "possession"])["w_e"].sum()
    log.info("Đã lưu %s: %d cạnh, %d possession, tổng w_e/possession ∈ [%.3f, %.3f], %.0fs",
             edge_path, len(edge_df), len(chk), chk.min(), chk.max(), t_explain)

    # ---------------- 3. độ đo chất lượng giải thích (test) ----------------
    test_idx = np.where(split_arr == "test")[0]
    fid = fidelity_table(model, [graphs[i] for i in test_idx], [masks[i] for i in test_idx], topk, seed=0)
    fid["idx"] = test_idx

    rng = np.random.default_rng(cfg["seed"])
    stab_idx = rng.choice(test_idx, size=min(args.stability_graphs, len(test_idx)), replace=False)
    gstab = [graphs[i] for i in stab_idx]
    base = [masks[i] for i in stab_idx]
    sp_runs, cos_runs = [], []
    gen = torch.Generator().manual_seed(cfg["seed"])
    for k in range(ecfg["stability_samples"]):
        noisy = []
        for g in gstab:
            h = g.clone()
            h.x = g.x + ecfg["stability_noise"] * torch.randn(g.x.shape, generator=gen)
            noisy.append(h)
        m_noisy, _ = explain_batch(explainer, noisy, args.batch_size, seed=cfg["seed"] + 100 * (k + 1))
        sims = [mask_similarity(a, b) for a, b in zip(base, m_noisy)]
        sp_runs.append([s["spearman"] for s in sims]); cos_runs.append([s["cosine"] for s in sims])
    # cùng đồ thị, không nhiễu, khởi tạo khác → độ lặp lại của chính GNNExplainer
    m_rep, _ = explain_batch(explainer, gstab, args.batch_size, seed=cfg["seed"] + 999)
    rep = [mask_similarity(a, b) for a, b in zip(base, m_rep)]
    rnd = [mask_similarity(torch.rand(g.edge_index.size(1), generator=torch.Generator().manual_seed(1)),
                           torch.rand(g.edge_index.size(1), generator=torch.Generator().manual_seed(2))) for g in gstab]

    def ms(vals):
        a = np.asarray(vals, dtype=float)
        return float(np.nanmean(a)), float(np.nanstd(a))

    metrics = []
    for name, col in [("fidelity_plus", "fidelity_plus"), ("fidelity_plus_random", "fidelity_plus_random"),
                      ("fidelity_minus", "fidelity_minus"), ("fidelity_minus_random", "fidelity_minus_random"),
                      ("sparsity_topk", "sparsity")]:
        m, s = ms(fid[col]); metrics.append({"metric": name, "mean": m, "std": s, "n": len(fid), "subset": "test"})
    pos = fid[fid["y"] == 1]
    for name, col in [("fidelity_plus_pos", "fidelity_plus"), ("fidelity_plus_random_pos", "fidelity_plus_random"),
                      ("fidelity_minus_pos", "fidelity_minus"), ("fidelity_minus_random_pos", "fidelity_minus_random")]:
        m, s = ms(pos[col]); metrics.append({"metric": name, "mean": m, "std": s, "n": len(pos), "subset": "test, y=1"})
    for name, vals in [("stability_spearman", np.concatenate(sp_runs)), ("stability_cosine", np.concatenate(cos_runs)),
                       ("repeatability_spearman", [r["spearman"] for r in rep]), ("repeatability_cosine", [r["cosine"] for r in rep]),
                       ("random_pair_spearman", [r["spearman"] for r in rnd]), ("random_pair_cosine", [r["cosine"] for r in rnd])]:
        m, s = ms(vals); metrics.append({"metric": name, "mean": m, "std": s, "n": len(gstab), "subset": "test (mẫu)"})
    metrics.append({"metric": "mask_std_mean", "mean": float(np.mean([m.std().item() for m in masks if m.numel() > 1])),
                    "std": 0.0, "n": len(masks), "subset": "all"})
    for name, v in (("explain_seconds_total", t_explain), ("explain_epochs", epochs), ("explain_lr", lr),
                    ("explain_edge_size", edge_size)):
        metrics.append({"metric": name, "mean": v, "std": 0.0, "n": len(graphs), "subset": "all"})
    mdf = pd.DataFrame(metrics)
    mdf.to_csv(out / f"explanation_metrics_{args.arch}.csv", index=False)
    fid.to_csv(ex_dir / f"fidelity_per_graph_{args.arch}.csv", index=False)
    print(f"\n=== Chất lượng giải thích – {args.arch.upper()} (top-k = {topk:.0%} cạnh, lr={lr}, epochs={epochs}) ===")
    print(mdf.to_string(index=False, float_format=lambda v: f"{v:.4f}"))

    # ---------------- 4. hình minh hoạ: possession dẫn đến bàn thắng (test) ----------------
    poss = pd.read_parquet(proc / "possessions.parquet")
    goals = set(map(tuple, poss.loc[poss["has_goal"], ["match_id", "possession"]].itertuples(index=False)))
    lu = load_lineups(raw)
    names = {int(r.player_id): (r.nickname if isinstance(r.nickname, str) and r.nickname else str(r.player).split()[-1])
             for r in lu.drop_duplicates("player_id").itertuples(index=False)}
    matches = pd.read_parquet(raw / "matches.parquet").set_index("match_id")
    cand = [i for i in test_idx if (int(graphs_raw[i].match_id), int(graphs_raw[i].possession)) in goals
            and graphs_raw[i].edge_index.size(1) >= 3]
    cand = sorted(cand, key=lambda i: -y_hats[i])
    ix_x, ix_y = NODE_FEATURES.index("mean_x"), NODE_FEATURES.index("mean_y")
    for i in cand[: args.n_examples]:
        g_raw = graphs_raw[i]
        xy = np.stack([g_raw.x[:, ix_x].numpy() * 120, g_raw.x[:, ix_y].numpy() * 80], axis=1)
        m = matches.loc[int(g_raw.match_id)]
        title = (f"Possession {int(g_raw.possession)} – {g_raw.team} (dẫn đến bàn thắng) | "
                 f"{m['home_team']} {m['home_score']}–{m['away_score']} {m['away_team']}, {m['match_date']}")
        p = ex_dir / f"example_{args.arch}_{int(g_raw.match_id)}_{int(g_raw.possession)}.png"
        plot_explanation(g_raw, masks[i], y_hats[i], xy, names, title, p, top_frac=topk)
        log.info("Đã vẽ %s", p)

    with open(ex_dir / f"run_info_{args.arch}.json", "w", encoding="utf-8") as f:
        json.dump({"checkpoint": str(ckpt), "epochs": epochs, "lr": lr, "edge_size": edge_size, "n_graphs": len(graphs),
                   "seconds": t_explain, "splits": splits, "tuned": bool(args.tune)}, f, indent=2, ensure_ascii=False)
    print(f"\nKết quả lưu tại {ex_dir} và {out / f'explanation_metrics_{args.arch}.csv'}")
