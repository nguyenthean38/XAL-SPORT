"""Kiểm chứng giải thích theo lô so với đơn lẻ (mục 4.3 báo cáo) → outputs/explanations/batched_vs_single.csv.

So sánh trên một mẫu đồ thị test: (a) đơn lẻ; (b) theo lô đã sửa (edge_size / B); (c) theo lô KHÔNG sửa
(mô phỏng lỗi cũ bằng cách đặt edge_size · B để bù lại phép chia). Thống kê: mean/std mask thô, độ thưa
top-30 %, tỉ lệ max/min của w_e, thời gian.
Dùng: python -X utf8 scripts/check_batched_explainer.py [config.yaml] [--arch gat] [--n 48]
"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve  # noqa: E402
from xai_football.explain.gnn_explainer import build_explainer, explain_batch, explain_graph  # noqa: E402
from xai_football.explain.metrics import normalise_mask, topk_mask  # noqa: E402
from xai_football.models.gnn import apply_norm, load_model  # noqa: E402


def stats(masks, name, secs):
    raw = torch.cat(masks)
    w = [normalise_mask(m) for m in masks]
    sp = float(np.mean([float(x[topk_mask(m, 0.3)].sum()) for m, x in zip(masks, w)]))
    ratio = float(np.mean([float(x.max() / max(x.min(), 1e-9)) for x in w if x.numel() > 1]))
    return {"mode": name, "raw_mean": float(raw.mean()), "raw_std": float(raw.std()), "sparsity_top30": sp,
            "w_max_over_min": ratio, "seconds": secs}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default=None)
    ap.add_argument("--arch", default="gat")
    ap.add_argument("--n", type=int, default=48)
    a = ap.parse_args()
    cfg = load_config(a.config)
    proc, out = resolve(cfg, "data.processed_dir"), resolve(cfg, "outputs_dir")
    model, norm, _ = load_model(out / "models" / f"{a.arch}_seed42.pt")
    tune = pd.read_csv(out / f"explanation_tuning_{a.arch}.csv").sort_values("score", ascending=False).iloc[0]
    epochs, lr, es = int(tune.epochs), float(tune.lr), float(tune.edge_size)
    gs = [apply_norm(g, norm) for g in torch.load(proc / "graphs" / "test.pt", weights_only=False)[: a.n]]
    rows = []
    ex = build_explainer(model, epochs=epochs, lr=lr, edge_size=es)
    t = time.time(); single = []
    for i, g in enumerate(gs):
        torch.manual_seed(i); single.append(explain_graph(ex, g)[0])
    rows.append(stats(single, "đơn lẻ", time.time() - t))
    t = time.time(); batched, _ = explain_batch(ex, gs, 64, seed=0)
    rows.append(stats(batched, "theo lô (đã sửa: edge_size/B)", time.time() - t))
    ex_bug = build_explainer(model, epochs=epochs, lr=lr, edge_size=es * len(gs))  # bù lại phép chia → như chưa sửa
    t = time.time(); bug, _ = explain_batch(ex_bug, gs, 64, seed=0)
    rows.append(stats(bug, "theo lô (chưa sửa: tổng theo lô)", time.time() - t))
    df = pd.DataFrame(rows)
    df.insert(0, "arch", a.arch); df["epochs"], df["lr"], df["edge_size"], df["n_graphs"] = epochs, lr, es, len(gs)
    (out / "explanations").mkdir(exist_ok=True)
    df.to_csv(out / "explanations" / f"batched_vs_single_{a.arch}.csv", index=False)
    print(df.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
