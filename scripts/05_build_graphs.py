"""Bước 5: dựng tập đồ thị possession cho GNN.

Mỗi possession → một đồ thị PyG (đỉnh = cầu thủ đội giữ bóng, cạnh = đường chuyền có
hướng, nhãn = possession dẫn đến cú sút). Đặc trưng chỉ dùng sự kiện **trước cú sút đầu
tiên** (``first_shot_index``) nên không rò rỉ nhãn. Chuẩn hoá z-score được làm ở bước 7.

Đầu vào : data/processed/events.parquet, possessions.parquet, split.json
Đầu ra  : data/processed/graphs/{train,val,test}.pt  (torch.save(list[Data]); đọc bằng
          torch.load(path, weights_only=False)),
          outputs/graph_dataset_stats.csv (split, n_graphs, pos_rate, mean_nodes, mean_edges, n_skipped).
"""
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
from xai_football.graphs.possession_graph import (  # noqa: E402
    EDGE_FEATURES, GRAPH_FEATURES, NODE_FEATURES, build_graph_dataset)

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("05_build_graphs")

SPLITS = ("train", "val", "test")


def split_stats(name: str, graphs: list, n_skipped: int) -> dict:
    """Một dòng thống kê cho ``graph_dataset_stats.csv``."""
    n = len(graphs)
    return {
        "split": name,
        "n_graphs": n,
        "pos_rate": float(np.mean([g.y.item() for g in graphs])) if n else float("nan"),
        "mean_nodes": float(np.mean([g.num_nodes for g in graphs])) if n else float("nan"),
        "mean_edges": float(np.mean([g.edge_index.shape[1] for g in graphs])) if n else float("nan"),
        "n_skipped": n_skipped,
    }


def check_graphs(graphs: list) -> None:
    """Kiểm tra hợp đồng giao diện (docs/DESIGN.md mục 2) cho toàn bộ danh sách đồ thị."""
    for g in graphs:
        assert g.x.ndim == 2 and g.x.shape[1] == len(NODE_FEATURES), g
        assert g.edge_attr.shape == (g.edge_index.shape[1], len(EDGE_FEATURES)), g
        assert g.u.shape == (1, len(GRAPH_FEATURES)), g
        assert g.y.shape == (1,) and g.y.dtype == torch.float32, g
        assert g.player_ids.dtype == torch.long and g.player_ids.shape[0] == g.x.shape[0], g
        assert g.edge_index.numel() == 0 or int(g.edge_index.max()) < g.x.shape[0], g
        assert torch.isfinite(g.x).all() and torch.isfinite(g.edge_attr).all() and torch.isfinite(g.u).all(), g
        assert isinstance(g.match_id, int) and isinstance(g.possession, int), g
        assert isinstance(g.team, str) and g.split in SPLITS, g


if __name__ == "__main__":
    cfg = load_config(sys.argv[1] if len(sys.argv) > 1 else None)
    set_seed(cfg["seed"])
    proc, out = resolve(cfg, "data.processed_dir"), resolve(cfg, "outputs_dir")
    graph_dir = proc / "graphs"
    graph_dir.mkdir(parents=True, exist_ok=True)

    events = pd.read_parquet(proc / "events.parquet")
    poss = pd.read_parquet(proc / "possessions.parquet")
    split = json.load(open(proc / "split.json", encoding="utf-8"))
    # split lấy từ split.json (nguồn chuẩn), đè lên cột split của possessions nếu có khác biệt
    match2split = {m: s for s, ids in split.items() for m in ids}
    poss = poss.assign(split=poss["match_id"].map(match2split))
    assert poss["split"].notna().all(), "Có trận không thuộc split nào trong split.json"

    t0 = time.time()
    rows = []
    for name in SPLITS:
        sub = poss[poss["split"] == name]
        graphs, n_skipped = build_graph_dataset(events, sub, return_skipped=True)
        check_graphs(graphs)
        assert all(g.split == name for g in graphs)
        torch.save(graphs, graph_dir / f"{name}.pt")
        rows.append(split_stats(name, graphs, n_skipped))
        log.info("%s: %d đồ thị (bỏ qua %d) → %s", name, len(graphs), n_skipped, graph_dir / f"{name}.pt")
    elapsed = time.time() - t0

    stats = pd.DataFrame(rows)
    stats.to_csv(out / "graph_dataset_stats.csv", index=False)

    print("\n=== Tập đồ thị possession (đặc trưng cắt trước cú sút đầu tiên) ===")
    print(stats.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(f"\nTổng: {stats['n_graphs'].sum()} đồ thị / {len(poss)} possession "
          f"(bỏ qua {stats['n_skipped'].sum()} possession không có đường chuyền hợp lệ hoặc < 2 cầu thủ)")
    print(f"F_node = {len(NODE_FEATURES)}, F_edge = {len(EDGE_FEATURES)}, F_graph = {len(GRAPH_FEATURES)}")
    print(f"NODE_FEATURES  = {NODE_FEATURES}")
    print(f"EDGE_FEATURES  = {EDGE_FEATURES}")
    print(f"GRAPH_FEATURES = {GRAPH_FEATURES}")
    print(f"Thời gian dựng: {elapsed:.1f}s. Đồ thị lưu tại {graph_dir}, thống kê tại {out / 'graph_dataset_stats.csv'}")
