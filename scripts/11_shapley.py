"""Bước 11: giá trị Shapley chính xác của từng cầu thủ trong từng possession (11a) và điểm theo trận (11b).

Mô hình: GAT seed 42 đã huấn luyện ở bước 07 trên UEFA Euro 2024 (KHÔNG huấn luyện lại). Với mỗi possession
duyệt hết 2^n nhóm con cầu thủ (n ≤ 11) theo hai hàm giá trị ``remove`` và ``mean`` (xem explain/shapley.py).

Đầu vào: data/processed/graphs/{train,val,test}.pt, outputs/models/{arch}_seed{seed}.pt,
         outputs/hc_player_match.csv (khung cầu thủ-trận đã lọc số phút, từ bước 09).
Đầu ra (trong outputs/shapley/):
  player_shapley_{remove,mean}.parquet  – mỗi dòng = (possession, cầu thủ): phi, v_single, n_players, y, y_hat, v_empty
  sanity_{remove,mean}.csv              – kiểm tra tính hiệu quả Σφ = v(N) − v(∅) và v(N) = ŷ của bước 07
  player_match_scores.csv               – điểm Shapley theo (trận, đội, cầu thủ) ghép vào khung bước 09

Dùng: python -X utf8 scripts/11_shapley.py [config.yaml] [--source-config config.yaml] [--mode both]
      Chạy dài: --part K/N (lưu parts rồi thoát) cho K = 0…N−1, sau đó --from-parts N.
      Giải khác (World Cup 2022): python -X utf8 scripts/11_shapley.py config_wc2022.yaml --source-config config.yaml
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
from xai_football.explain.shapley import (MODES, graph_rows, player_match_scores, rebase, rows_to_frame,  # noqa: E402
                                          shapley_graph)
from xai_football.models.gnn import load_model  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("shapley")
KEY = ["match_id", "team", "player_id"]


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default=None)
    ap.add_argument("--source-config", default=None, help="config của giải đã huấn luyện mô hình (mặc định = config)")
    ap.add_argument("--arch", default="gat", choices=["gat", "gcn"])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--mode", default="both", choices=[*MODES, "both"])
    ap.add_argument("--chunk", type=int, default=4096, help="số nhóm con mỗi lần chạy mô hình")
    ap.add_argument("--limit", type=int, default=None, help="chỉ chạy N đồ thị đầu (thử nhanh)")
    ap.add_argument("--part", default=None, help="K/N: chỉ tính phần K rồi lưu parts_{mode}_KofN.parquet và thoát")
    ap.add_argument("--from-parts", type=int, default=None, help="N: ghép N phần đã có")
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


def run(model, norm, graphs, mode: str, chunk: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows, checks = [], []
    t0 = time.time()
    for k, g in enumerate(graphs):
        res = shapley_graph(model, norm, g, mode=mode, chunk=chunk)
        rows.extend(graph_rows(g, res))
        checks.append(dict(match_id=int(g.match_id), possession=int(g.possession), n_players=int(g.x.size(0)),
                           v_full=res["v_full"], v_empty=res["v_empty"], sum_phi=float(res["phi"].sum()),
                           gap=res["gap"]))
        if (k + 1) % 500 == 0:
            log.info("[%s] %d/%d đồ thị, %.0f s", mode, k + 1, len(graphs), time.time() - t0)
    return rows_to_frame(rows), pd.DataFrame(checks)


def sanity(df_chk: pd.DataFrame, ref: pd.DataFrame | None) -> dict:
    """Tóm tắt kiểm tra: sai lệch tính hiệu quả và độ khớp v(N) với ŷ đã lưu ở bước 07/10."""
    out = {"n_graphs": int(len(df_chk)), "n_subsets": float((2.0 ** df_chk.n_players).sum()),
           "max_efficiency_gap": float(df_chk.gap.max()), "mean_v_full": float(df_chk.v_full.mean()),
           "mean_v_empty": float(df_chk.v_empty.mean()), "mean_sum_phi": float(df_chk.sum_phi.mean())}
    if ref is not None:
        m = df_chk.merge(ref, on=["match_id", "possession"], how="inner")
        out["n_matched_step07"] = int(len(m))
        out["max_abs_diff_vs_step07"] = float((m.v_full - m.y_hat).abs().max()) if len(m) else float("nan")
    return out


if __name__ == "__main__":
    args = parse_args()
    cfg = load_config(args.config)
    src_cfg = load_config(args.source_config) if args.source_config else cfg
    set_seed(cfg["seed"])
    torch.set_grad_enabled(False)
    proc, out = resolve(cfg, "data.processed_dir"), resolve(cfg, "outputs_dir")
    sdir = out / "shapley"
    sdir.mkdir(parents=True, exist_ok=True)
    model, norm, hp = load_model(resolve(src_cfg, "outputs_dir") / "models" / f"{args.arch}_seed{args.seed}.pt")
    graphs = load_graphs(proc)
    if args.limit:
        graphs = graphs[: args.limit]
    modes = list(MODES) if args.mode == "both" else [args.mode]
    log.info("%d đồ thị, %.0f nhóm con mỗi hàm giá trị, mô hình %s seed %d", len(graphs),
             sum(2.0 ** g.x.size(0) for g in graphs), args.arch, args.seed)

    # ---------------- 11a: Shapley theo possession ----------------
    if args.part:
        k, n = map(int, args.part.split("/"))
        # chia theo số nhóm con (không phải số đồ thị) để các phần chạy lâu tương đương nhau
        cost = np.cumsum([2.0 ** g.x.size(0) for g in graphs])
        lo, hi = np.searchsorted(cost, [cost[-1] * k / n, cost[-1] * (k + 1) / n], side="left")
        hi = len(graphs) if k == n - 1 else hi
        for mode in modes:
            df, chk = run(model, norm, graphs[lo:hi], mode, args.chunk)
            df.to_parquet(sdir / f"parts_{mode}_{k}of{n}.parquet", index=False)
            chk.to_csv(sdir / f"parts_check_{mode}_{k}of{n}.csv", index=False)
            log.info("[%s] phần %d/%d: đồ thị %d–%d, sai lệch hiệu quả lớn nhất %.2e", mode, k, n, lo, hi, chk.gap.max())
        sys.exit(0)

    # ŷ tham chiếu đã lưu: bước 07 (giải nguồn) hoặc bước 10 (giải ngoài)
    ref = None
    if (out / "gnn_predictions.csv").exists():
        p = pd.read_csv(out / "gnn_predictions.csv")
        ref = p[(p.model == args.arch) & (p.seed == args.seed)][["match_id", "possession", "y_hat"]]
    elif (out / "generalization_yhat.csv").exists():
        p = pd.read_csv(out / "generalization_yhat.csv")
        col = f"y_hat_{args.arch}" if f"y_hat_{args.arch}" in p.columns else "y_hat"
        if col in p.columns:
            if "model" in p.columns:
                p = p[p.model == args.arch]
            ref = p[["match_id", "possession", col]].rename(columns={col: "y_hat"})

    result, summary = {}, []
    for mode in modes:
        if args.from_parts:
            n = args.from_parts
            df = pd.concat([pd.read_parquet(sdir / f"parts_{mode}_{k}of{n}.parquet") for k in range(n)], ignore_index=True)
            chk = pd.concat([pd.read_csv(sdir / f"parts_check_{mode}_{k}of{n}.csv") for k in range(n)], ignore_index=True)
        else:
            df, chk = run(model, norm, graphs, mode, args.chunk)
        assert chk.gap.max() < 1e-5, f"[{mode}] vi phạm tính hiệu quả: {chk.gap.max():.2e}"
        if not args.limit:
            assert len(chk) == len(graphs), f"[{mode}] thiếu đồ thị: {len(chk)}/{len(graphs)}"
        df.to_parquet(sdir / f"player_shapley_{mode}.parquet", index=False)
        s = {"mode": mode, **sanity(chk, ref)}
        summary.append(s)
        pd.DataFrame([s]).to_csv(sdir / f"sanity_{mode}.csv", index=False)
        result[mode] = df
        log.info("[%s] %s", mode, json.dumps(s, ensure_ascii=False))

    # ---------------- 11b: điểm cầu thủ theo trận ----------------
    frame_path = out / "hc_player_match.csv"
    if not frame_path.exists():
        log.warning("Không có %s → bỏ qua 11b", frame_path)
        sys.exit(0)
    frame = pd.read_csv(frame_path)
    frame["player_id"] = frame["player_id"].astype("int64")
    # đường cơ sở thay thế: tỉ lệ possession có sút của tập train GIẢI NGUỒN (hằng số, không dùng mô hình)
    src_graphs = graphs if src_cfg is cfg else load_graphs(resolve(src_cfg, "data.processed_dir"))
    prior = float(np.mean([float(g.y.view(-1)[0]) for g in src_graphs if g.split == "train"]))
    for mode, df in result.items():
        for name, d in ((f"shap_{mode}", df), (f"shap_{mode}_prior", rebase(df, prior))):
            frame = frame.merge(player_match_scores(d, name=name), on=KEY, how="left")
            frame[f"{name}_raw"] = frame[f"{name}_raw"].fillna(0.0)
            frame[f"{name}_n_poss"] = frame[f"{name}_n_poss"].fillna(0).astype(int)
            frame = frame.rename(columns={f"{name}_raw": name})
        frame = frame.rename(columns={f"shap_{mode}_n_poss": "shap_n_poss"}) if "shap_n_poss" not in frame else frame
        frame = frame.drop(columns=[c for c in frame.columns if c.endswith("_n_poss") and c != "shap_n_poss"])
    frame.to_csv(sdir / "player_match_scores.csv", index=False)
    (sdir / "run_info.json").write_text(json.dumps({"arch": args.arch, "seed": args.seed, "prior_train_rate": prior,
                                                    "summary": summary}, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n=== Shapley chính xác ({args.arch.upper()} seed {args.seed}) ===")
    print(pd.DataFrame(summary).to_string(index=False, float_format=lambda v: f"{v:.6g}"))
    print(f"\nTỉ lệ nền (train, giải nguồn) dùng cho biến thể *_prior: {prior:.4f}")
    cols = [c for c in frame.columns if c.startswith("shap_") and c != "shap_n_poss"]
    print(f"Điểm cầu thủ-trận: {len(frame)} dòng → {sdir / 'player_match_scores.csv'}")
    print(frame[cols + ["xg_xa"]].corr(method="spearman").round(3).to_string())
