"""Các biến thể đồ thị possession GIỮ thông tin mà bản gộp làm mất (bước 21).

Bản gộp của pipeline (``agg``) gộp các đường chuyền lặp giữa cùng một cặp có hướng và không lưu thứ tự của đường chuyền.
Ba biến thể dưới đây chỉ thay đổi đúng một thứ mỗi lần, để tách riêng ảnh hưởng của từng loại thông tin:

  ``multi`` – bỏ gộp: mỗi đường chuyền là một cạnh riêng với đặc trưng của chính nó (không lấy trung bình). Cột 0 của
              đặc trưng cạnh = 1 / số đường chuyền (tỉ trọng của một đường chuyền), tức KHÔNG thêm thông tin thứ tự.
  ``seq``   – ``multi`` + thứ tự thời gian trên cạnh: cột 0 = k / số đường chuyền (k = 1 cho đường chuyền đầu tiên).
  ``seqn``  – ``seq`` + thứ tự thời gian trên đỉnh: thêm một đặc trưng đỉnh ``last_order`` = vị trí lần xuất hiện CUỐI
              của cầu thủ trong chuỗi sự kiện (chia cho số sự kiện), bên cạnh ``order`` (lần xuất hiện đầu) đã có.
              GATv2 chỉ dùng đặc trưng cạnh để tính hệ số chú ý, nên biến thể này đưa thứ tự vào qua kênh đỉnh, kênh
              mà thông điệp thực sự mang theo.

  ``end``   – ``seqn`` + TRẠNG THÁI CUỐI của chuỗi, đặt trên đỉnh của cầu thủ đang có bóng ngay trước điểm cắt: bốn đặc
              trưng đỉnh ``is_last`` (1 cho cầu thủ đó, 0 cho người khác) và ``end_x``, ``end_y``, ``end_dist_goal`` (vị trí
              bóng cuối cùng và khoảng cách tới khung thành; bằng 0 ở các đỉnh khác). Đây là dạng cô đọng nhất của thông
              tin trình tự: chuỗi kết thúc ở đâu và ở chân ai. Mọi sự kiện dùng ở đây đều nằm TRƯỚC điểm cắt đối xứng,
              tức cùng lượng thông tin mà VAEP-lite được thấy, nên không rò rỉ nhãn.

Tập đỉnh, 18 đặc trưng đỉnh gốc, đặc trưng mức đồ thị và nhãn giống hệt bản gộp ở mọi biến thể.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import torch
from torch_geometric.data import Data

from .possession_graph import EDGE_FEATURES, EDGE_FEATURES_SEQ, NODE_FEATURES, iter_possessions_fast, possession_to_graph

VARIANTS = ("multi", "seq", "seqn", "end")
VARIANT_LABELS = {"agg": "Gộp cạnh (đồ thị hiện dùng)",
                  "multi": "Bỏ gộp: mỗi đường chuyền một cạnh",
                  "seq": "Bỏ gộp + thứ tự thời gian trên cạnh",
                  "seqn": "Bỏ gộp + thứ tự trên cạnh và trên đỉnh",
                  "end": "Như trên + trạng thái cuối của chuỗi trên đỉnh"}
NODE_FEATURES_SEQN = [*NODE_FEATURES, "last_order"]
NODE_FEATURES_END = [*NODE_FEATURES_SEQN, "is_last", "end_x", "end_y", "end_dist_goal"]
_TOUCH = ("Pass", "Carry", "Dribble", "Ball Receipt*")           # như possession_graph.TOUCH_TYPES


def end_state(g: pd.DataFrame) -> tuple[int, float, float] | None:
    """(cầu thủ đang có bóng, x, y) ngay trước điểm cắt của possession; toạ độ đã chuẩn hoá về [0, 1].

    Lấy sự kiện chạm bóng cuối cùng có toạ độ (cùng các loại sự kiện với đặc trưng đỉnh). Nếu đó là một đường chuyền có
    người nhận và có điểm đến thì bóng đang ở điểm đến, trong chân người nhận; nếu là một pha dẫn bóng có điểm đến thì
    bóng ở điểm đến, vẫn của người dẫn; còn lại là vị trí của chính sự kiện đó."""
    g = g[g["player_id"].notna()]
    ok = g["type"].isin(_TOUCH).to_numpy() & np.isfinite(g["x"].to_numpy(dtype=np.float64)) \
        & np.isfinite(g["y"].to_numpy(dtype=np.float64))
    if not ok.any():
        return None
    r = g.iloc[int(np.flatnonzero(ok)[-1])]
    ex, ey = float(r["end_x"]), float(r["end_y"])
    has_end = np.isfinite(ex) and np.isfinite(ey)
    rec = float(r["pass_recipient_id"])
    if r["type"] == "Pass" and np.isfinite(rec) and has_end:
        return int(rec), ex, ey
    if r["type"] == "Carry" and has_end:
        return int(r["player_id"]), ex, ey
    return int(r["player_id"]), float(r["x"]), float(r["y"])


def last_order(g: pd.DataFrame, player_ids: list[int]) -> np.ndarray:
    """Vị trí lần xuất hiện cuối của từng cầu thủ trong chuỗi sự kiện có ``player_id`` (0-based, chia cho số sự kiện).

    Cùng quy ước với đặc trưng ``order`` của ``possession_to_graph`` (lần xuất hiện đầu): cầu thủ chỉ là người nhận,
    không có sự kiện nào của riêng mình trước điểm cắt, nhận giá trị 1."""
    pid = g.loc[g["player_id"].notna(), "player_id"].to_numpy(dtype=np.float64).astype(np.int64)
    n_ev = max(len(pid), 1)
    last = {int(p): k for k, p in enumerate(pid)}                 # ghi đè → còn lại chỉ số cuối cùng
    return np.array([last.get(int(p), n_ev) / n_ev for p in player_ids], dtype=np.float32)


def to_variant(row, g: pd.DataFrame, variant: str) -> Data | None:
    """Đồ thị của một possession theo ``variant``."""
    if variant not in VARIANTS:
        raise ValueError(f"variant phải thuộc {VARIANTS}")
    d = possession_to_graph(row, g, aggregate=False)
    if d is None:
        return None
    if variant == "multi":
        d.edge_attr[:, 0] = 1.0 / d.edge_attr.size(0)
    elif variant in ("seqn", "end"):
        pids = d.player_ids.tolist()
        extra = [torch.from_numpy(last_order(g, pids)).view(-1, 1)]
        if variant == "end":
            e = torch.zeros(len(pids), 4)
            st = end_state(g)
            if st is not None and st[0] in pids:
                # khoảng cách tới khung thành theo cùng công thức với đặc trưng đỉnh mean_dist_goal (sân 120 × 80, chia 120)
                dist = float(np.hypot((1.0 - st[1]) * 120.0, (st[2] - 0.5) * 80.0) / 120.0)
                e[pids.index(st[0])] = torch.tensor([1.0, st[1], st[2], dist])
            extra.append(e)
        d.x = torch.cat([d.x, *extra], dim=1)
    return d


def build_variant_dataset(events: pd.DataFrame, poss: pd.DataFrame, variant: str) -> list[Data]:
    """Mọi possession dựng được đồ thị, theo thứ tự của ``iter_possessions_fast``."""
    out = []
    for row, g in iter_possessions_fast(events, poss):
        d = to_variant(row, g, variant)
        if d is not None:
            out.append(d)
    return out


def edge_feature_names(variant: str) -> list[str]:
    return list(EDGE_FEATURES) if variant in ("agg", "multi") else list(EDGE_FEATURES_SEQ)
