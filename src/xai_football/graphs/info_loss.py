"""Đo mức mất thông tin khi một possession (chuỗi đường chuyền có thứ tự) được gộp thành đồ thị.

Đồ thị possession của pipeline (``possession_graph.possession_to_graph``, ``aggregate=True``) gộp mọi đường chuyền
giữa cùng một cặp CÓ HƯỚNG thành một cạnh. Ví dụ A→B, B→A, A→B cho 2 cạnh: A→B (2 đường chuyền) và B→A (1).
Module này đếm chính xác điều đó trên chuỗi đường chuyền gốc, dùng CÙNG bộ lọc đường chuyền hợp lệ với
``possession_to_graph`` để số cạnh ở đây trùng số cạnh của đồ thị đã dựng.

Ba mức (``level``), loại trừ nhau:
  0 ``khong_lap``     – mỗi cầu thủ chuyền tối đa một lần: mỗi đường chuyền là một cạnh, không có gì bị gộp;
  1 ``lap_nguoi``     – có cầu thủ chuyền ≥ 2 lần nhưng không cặp có hướng nào lặp lại: không cạnh nào bị gộp,
                        nhưng thứ tự giữa các cạnh đi ra từ cùng một cầu thủ không còn trong đồ thị;
  2 ``gop_canh``      – có cặp có hướng lặp lại: ít nhất một cạnh là gộp của ≥ 2 đường chuyền (đặc trưng lấy trung bình).
"""
from __future__ import annotations

from collections import Counter

import numpy as np
import pandas as pd

LEVELS = {0: "khong_lap", 1: "lap_nguoi", 2: "gop_canh"}
LEVEL_LABELS = {0: "Không lặp: mỗi cầu thủ chuyền ≤ 1 lần",
                1: "Lặp người chuyền, không gộp cạnh",
                2: "Có cạnh bị gộp (cặp có hướng lặp lại)"}


def pass_pairs(g: pd.DataFrame) -> list[tuple[int, int]]:
    """Chuỗi (người chuyền, người nhận) theo thứ tự thời gian của một possession.

    ``g``: sự kiện của đội giữ bóng, đã cắt và sắp xếp (như đầu vào của ``possession_to_graph``). Bộ lọc giống hệt
    ``possession_to_graph``: sự kiện có ``player_id``, loại Pass, có người nhận và đủ toạ độ đầu / cuối."""
    g = g[g["player_id"].notna()]
    if len(g) == 0:
        return []
    ok = ((g["type"].to_numpy(dtype=object) == "Pass")
          & np.isfinite(g["pass_recipient_id"].to_numpy(dtype=np.float64))
          & np.isfinite(g["x"].to_numpy(dtype=np.float64))
          & np.isfinite(g["end_x"].to_numpy(dtype=np.float64))
          & np.isfinite(g["end_y"].to_numpy(dtype=np.float64)))
    a = g["player_id"].to_numpy(dtype=np.float64)[ok].astype(np.int64)
    b = g["pass_recipient_id"].to_numpy(dtype=np.float64)[ok].astype(np.int64)
    return list(zip(a.tolist(), b.tolist()))


def collapse_stats(pairs: list[tuple[int, int]]) -> dict:
    """Thống kê gộp của một chuỗi đường chuyền. Chuỗi rỗng → mọi số đếm bằng 0, ``level`` = 0."""
    n = len(pairs)
    if n == 0:
        return dict(n_passes=0, n_edges=0, n_pairs_undirected=0, merged_passes=0, compression=float("nan"),
                    max_multiplicity=0, n_merged_edges=0, has_reciprocal=False, max_passes_by_player=0, level=0)
    edge = Counter(pairs)
    und = {frozenset(p) for p in pairs}
    by_player = Counter(a for a, _ in pairs)
    max_mult = max(edge.values())
    max_by = max(by_player.values())
    level = 2 if max_mult >= 2 else (1 if max_by >= 2 else 0)
    return dict(n_passes=n, n_edges=len(edge), n_pairs_undirected=len(und), merged_passes=n - len(edge),
                compression=n / len(edge), max_multiplicity=max_mult,
                n_merged_edges=sum(1 for c in edge.values() if c >= 2),
                has_reciprocal=any((b, a) in edge for a, b in edge if a != b),
                max_passes_by_player=max_by, level=level)
