"""Chuyển mỗi possession thành đồ thị PyG cho bài toán phân loại đồ thị.

Đỉnh  = cầu thủ của đội giữ bóng tham gia possession (chạm bóng hoặc là người
        nhận của một đường chuyền).
Cạnh  = đường chuyền có hướng (passer → recipient), gộp các đường chuyền lặp lại
        giữa cùng một cặp cầu thủ.
Nhãn  = possession có dẫn đến cú sút hay không. Đặc trưng chỉ dùng các sự kiện có
        ``index < cut_index`` (cắt đối xứng: bỏ cú sút và các hành động thất bại ở cuối,
        xem ``preprocess.label_target``) nên không rò rỉ nhãn.

Mỗi ``Data`` gồm: ``x [n, F_node]``, ``edge_index [2, E]``, ``edge_attr [E, F_edge]``,
``y [1]`` (float), ``u [1, F_graph]`` và các thuộc tính truy ngược ``player_ids``
(LongTensor cùng thứ tự với ``x``), ``match_id`` (int), ``possession`` (int),
``team`` (str), ``split`` (str) – dùng khi tính Hybrid Centrality.

Chuẩn hoá z-score KHÔNG làm ở đây (bước 7 fit mean/std trên train và lưu vào checkpoint).
Lưu ý: ``edge_attr[:, 0]`` (``count``) là tỉ trọng số đường chuyền của cạnh, luôn dương. GCN của bước 07
KHÔNG dùng đặc trưng cạnh (kể cả làm ``edge_weight``); chỉ GAT dùng.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd
import torch
from torch_geometric.data import Data

from ..data.possessions import cut_bound, POSITION_GROUPS, position_group

log = logging.getLogger(__name__)

# Sự kiện được coi là "chạm bóng" của một cầu thủ (không gồm Shot vì đã bị cắt).
TOUCH_TYPES = ("Pass", "Carry", "Dribble", "Ball Receipt*")

NODE_FEATURES = [
    "mean_x", "mean_y", "max_x", "first_x", "last_x",
    "n_touches", "n_pass_made", "n_pass_recv", "n_carry", "prog_dist",
    "under_pressure_rate", "order",
    *[f"pos_{g}" for g in POSITION_GROUPS],
    # bổ sung
    "pass_completion",   # tỉ lệ đường chuyền thành công của cầu thủ (0 nếu không chuyền)
    "mean_dist_goal",    # khoảng cách trung bình tới khung thành (chuẩn hoá theo chiều dài sân)
]
EDGE_FEATURES = [
    "count", "completion", "mean_len", "mean_dx", "mean_end_x", "mean_end_y", "pressure",
    # bổ sung
    "mean_x", "mean_y",  # điểm xuất phát trung bình của đường chuyền
]
# Biến thể giữ trình tự (``aggregate=False``): cùng số chiều, cột 0 là thứ tự thời gian thay cho tỉ trọng.
EDGE_FEATURES_SEQ = ["t_order", *EDGE_FEATURES[1:]]
PLAY_PATTERNS = ["Regular Play", "From Corner", "From Free Kick", "From Throw In", "From Counter",
                 "From Goal Kick", "From Keeper", "From Kick Off", "Other"]
GRAPH_FEATURES = [
    "start_x", "start_y", "n_events", "duration", *[f"pp_{i}" for i in range(len(PLAY_PATTERNS))],
    # bổ sung
    "n_passes",          # số đường chuyền / 30 (cắt ở 2)
    "n_players",         # số cầu thủ tham gia / 11
    "pass_completion",   # tỉ lệ chuyền thành công của cả possession
    "period",            # 0 = hiệp 1, 1 = hiệp 2 trở đi
]

_NODE_COL = {c: i for i, c in enumerate(NODE_FEATURES)}
_GRAPH_COL = {c: i for i, c in enumerate(GRAPH_FEATURES)}


def _bool_array(s: pd.Series) -> np.ndarray:
    """Chuyển cột có thể chứa NaN/None thành mảng bool."""
    if s.dtype == bool:
        return s.to_numpy()
    return s.fillna(False).astype(bool).to_numpy()


def possession_to_graph(row, g: pd.DataFrame, aggregate: bool = True) -> Data | None:
    """Dựng đồ thị cho 1 possession.

    ``row``: dòng của bảng possession (namedtuple hoặc Series, cần ``match_id, possession,
    team, y, play_pattern``); ``g``: sự kiện của đội giữ bóng (đã cắt trước cú sút, đã sắp xếp
    theo thời gian). Trả ``None`` nếu không đủ dữ liệu (không có đường chuyền hợp lệ hoặc
    < 2 cầu thủ).

    ``aggregate=True`` (mặc định, đồ thị dùng trong toàn bộ pipeline): các đường chuyền lặp lại giữa cùng một
    cặp có hướng gộp thành MỘT cạnh, đặc trưng cạnh là trung bình, cột 0 = tỉ trọng số đường chuyền.
    ``aggregate=False`` (biến thể giữ trình tự, bước 21): MỖI đường chuyền là một cạnh riêng (đa đồ thị), đặc
    trưng cạnh là của chính đường chuyền đó, cột 0 = thứ tự thời gian (k / số đường chuyền, k = 1…n). Đỉnh, đặc
    trưng đỉnh, đặc trưng mức đồ thị và số chiều đặc trưng cạnh giống hệt bản gộp (xem ``EDGE_FEATURES_SEQ``).
    """
    g = g[g["player_id"].notna()]
    if len(g) == 0:
        return None

    typ = g["type"].to_numpy(dtype=object)
    pid = g["player_id"].to_numpy(dtype=np.float64).astype(np.int64)
    x = g["x"].to_numpy(dtype=np.float64)
    y = g["y"].to_numpy(dtype=np.float64)
    end_x = g["end_x"].to_numpy(dtype=np.float64)
    end_y = g["end_y"].to_numpy(dtype=np.float64)
    rec = g["pass_recipient_id"].to_numpy(dtype=np.float64)
    up = _bool_array(g["under_pressure"]) if "under_pressure" in g else np.zeros(len(g), dtype=bool)
    outcome = g["pass_outcome"].to_numpy(dtype=object)
    plen = g["pass_length"].to_numpy(dtype=np.float64) if "pass_length" in g else np.full(len(g), np.nan)
    dgoal = g["dist_goal"].to_numpy(dtype=np.float64) if "dist_goal" in g else np.full(len(g), np.nan)
    pos = g["position"].to_numpy(dtype=object) if "position" in g else np.full(len(g), None, dtype=object)

    is_touch = np.isin(typ, TOUCH_TYPES) & np.isfinite(x) & np.isfinite(y)
    is_pass = (typ == "Pass") & np.isfinite(rec) & np.isfinite(x) & np.isfinite(end_x) & np.isfinite(end_y)
    if not is_pass.any():
        return None

    # Danh sách cầu thủ theo thứ tự xuất hiện (chạm bóng trước, rồi người nhận chưa chạm bóng).
    players = pd.unique(np.concatenate([pid[is_touch], rec[is_pass].astype(np.int64)]))
    players = [int(p) for p in players]
    if len(players) < 2:
        return None
    idx = {p: i for i, p in enumerate(players)}
    n_players = len(players)
    n_ev = max(len(g), 1)
    n_pass = int(is_pass.sum())

    # ---------------- node features ----------------
    X = np.zeros((n_players, len(NODE_FEATURES)), dtype=np.float64)
    c = _NODE_COL
    # thứ tự xuất hiện đầu tiên (trên mọi sự kiện có player_id) và vị trí (giá trị đầu tiên khác None)
    first_order: dict[int, int] = {}
    pos_map: dict[int, str | None] = {}
    for k in range(len(g)):
        p = int(pid[k])
        if p in idx:
            first_order.setdefault(p, k)
            if pos_map.get(p) is None and isinstance(pos[k], str):
                pos_map[p] = pos[k]

    # chạm bóng
    touched = np.zeros(n_players, dtype=bool)
    for k in np.flatnonzero(is_touch):
        i = idx[int(pid[k])]
        xi, yi = x[k], y[k]
        if not touched[i]:
            X[i, c["first_x"]] = xi
            X[i, c["max_x"]] = xi
            touched[i] = True
        X[i, c["n_touches"]] += 1
        X[i, c["mean_x"]] += xi
        X[i, c["mean_y"]] += yi
        X[i, c["max_x"]] = max(X[i, c["max_x"]], xi)
        X[i, c["last_x"]] = xi
        X[i, c["under_pressure_rate"]] += float(up[k])
        if np.isfinite(dgoal[k]):
            X[i, c["mean_dist_goal"]] += dgoal[k]
        t = typ[k]
        if t == "Pass":
            X[i, c["n_pass_made"]] += 1
            if np.isfinite(end_x[k]):
                X[i, c["prog_dist"]] += end_x[k] - xi
            if outcome[k] == "Complete":
                X[i, c["pass_completion"]] += 1
        elif t == "Carry":
            X[i, c["n_carry"]] += 1
            if np.isfinite(end_x[k]):
                X[i, c["prog_dist"]] += end_x[k] - xi
    # người nhận
    pass_rows = np.flatnonzero(is_pass)
    for k in pass_rows:
        X[idx[int(rec[k])], c["n_pass_recv"]] += 1

    for p, i in idx.items():
        nt = X[i, c["n_touches"]]
        if nt > 0:
            X[i, c["mean_x"]] /= nt
            X[i, c["mean_y"]] /= nt
            X[i, c["under_pressure_rate"]] /= nt
            X[i, c["mean_dist_goal"]] /= nt
        else:
            # chỉ là người nhận (chạm bóng bị cắt sau cú sút hoặc chuyền hỏng) → vị trí = điểm đến
            # của đường chuyền cuối cùng tới cầu thủ này
            k = pass_rows[rec[pass_rows].astype(np.int64) == p][-1]
            X[i, [c["mean_x"], c["max_x"], c["first_x"], c["last_x"]]] = end_x[k]
            X[i, c["mean_y"]] = end_y[k]
            X[i, c["mean_dist_goal"]] = float(np.hypot((1.0 - end_x[k]) * 120.0, (end_y[k] - 0.5) * 80.0) / 120.0)
        npm = X[i, c["n_pass_made"]]
        if npm > 0:
            X[i, c["pass_completion"]] /= npm
        X[i, c["order"]] = first_order.get(p, n_ev) / n_ev
        X[i, c[f"pos_{position_group(pos_map.get(p))}"]] = 1.0
    # chuẩn hoá đếm theo độ dài possession
    for name in ("n_touches", "n_pass_made", "n_pass_recv", "n_carry"):
        X[:, c[name]] /= n_ev

    # ---------------- edges ----------------
    agg: dict[tuple, np.ndarray] = {}
    for j, k in enumerate(pass_rows):
        key = (idx[int(pid[k])], idx[int(rec[k])])
        if not aggregate:
            key = (*key, j)                       # mỗi đường chuyền một khoá riêng → không gộp
        d = agg.get(key)
        if d is None:
            d = agg[key] = np.zeros(len(EDGE_FEATURES), dtype=np.float64)
        d[0] += 1
        d[1] += 1.0 if outcome[k] == "Complete" else 0.0
        d[2] += plen[k] / 120.0 if np.isfinite(plen[k]) else float(np.hypot((end_x[k] - x[k]) * 120.0,
                                                                              (end_y[k] - y[k]) * 80.0) / 120.0)
        d[3] += end_x[k] - x[k]
        d[4] += end_x[k]
        d[5] += end_y[k]
        d[6] += float(up[k])
        d[7] += x[k]
        d[8] += y[k]
    ei = np.array([key[:2] for key in agg], dtype=np.int64).T                # [2, E]
    ea = np.stack(list(agg.values()))                                        # [E, F_edge] (tổng)
    cnt = ea[:, :1].copy()
    ea = ea / cnt                                                            # trung bình theo cạnh
    if aggregate:
        ea[:, 0] = cnt[:, 0] / n_pass                                        # count = tỉ lệ số đường chuyền
    else:
        ea[:, 0] = np.arange(1, n_pass + 1, dtype=np.float64) / n_pass       # t_order = thứ tự thời gian của đường chuyền

    # ---------------- graph-level ----------------
    u = np.zeros(len(GRAPH_FEATURES), dtype=np.float64)
    gc = _GRAPH_COL
    k0 = int(np.flatnonzero(is_touch | is_pass)[0])                          # sự kiện đầu tiên có toạ độ
    u[gc["start_x"]], u[gc["start_y"]] = x[k0], y[k0]
    u[gc["n_events"]] = min(len(g) / 50.0, 2.0)
    dur = g["duration"].to_numpy(dtype=np.float64) if "duration" in g else np.zeros(len(g))
    u[gc["duration"]] = min(float(np.nansum(dur)) / 60.0, 2.0)
    pp = str(row.play_pattern) if str(row.play_pattern) in PLAY_PATTERNS else "Other"
    u[gc[f"pp_{PLAY_PATTERNS.index(pp)}"]] = 1.0
    u[gc["n_passes"]] = min(n_pass / 30.0, 2.0)
    u[gc["n_players"]] = n_players / 11.0
    u[gc["pass_completion"]] = float(np.sum(outcome[pass_rows] == "Complete")) / n_pass
    period = getattr(row, "period", None)
    if period is None and "period" in g:
        period = g["period"].iloc[0]
    u[gc["period"]] = 1.0 if period is not None and int(period) >= 2 else 0.0

    # ---------------- bảo vệ NaN/inf ----------------
    for name, arr in (("x", X), ("edge_attr", ea), ("u", u)):
        bad = ~np.isfinite(arr)
        if bad.any():
            log.warning("possession (%s, %s): %d giá trị không hữu hạn trong %s → thay bằng 0",
                        row.match_id, row.possession, int(bad.sum()), name)
            arr[bad] = 0.0

    data = Data(x=torch.from_numpy(X.astype(np.float32)),
                edge_index=torch.from_numpy(np.ascontiguousarray(ei)),
                edge_attr=torch.from_numpy(ea.astype(np.float32)),
                y=torch.tensor([float(row.y)], dtype=torch.float32),
                u=torch.from_numpy(u.astype(np.float32)).unsqueeze(0))
    data.player_ids = torch.tensor(players, dtype=torch.long)
    data.match_id = int(row.match_id)
    data.possession = int(row.possession)
    data.team = str(row.team)
    data.split = str(getattr(row, "split", "train"))
    return data


def iter_possessions_fast(events: pd.DataFrame, poss: pd.DataFrame):
    """Giống ``data.possessions.iter_possessions`` (cùng kết quả) nhưng sắp xếp một lần
    trên toàn bộ bảng rồi cắt theo nhóm, nhanh hơn ~10 lần với 7k possession."""
    ev = events[events["team"] == events["possession_team"]]
    ev = ev.sort_values(["match_id", "possession", "period", "timestamp", "index"], kind="mergesort")
    groups = ev.groupby(["match_id", "possession"], sort=False).indices
    for row in poss.itertuples(index=False):
        loc = groups.get((row.match_id, row.possession))
        if loc is None:
            continue
        g = ev.iloc[loc]
        g = g[g["index"] < cut_bound(row)]
        yield row, g


def build_graph_dataset(events: pd.DataFrame, poss: pd.DataFrame,
                        return_skipped: bool = False, aggregate: bool = True) -> list[Data] | tuple[list[Data], int]:
    """Dựng danh sách ``Data`` cho mọi possession trong ``poss``.

    Possession không có đường chuyền hợp lệ (hoặc < 2 cầu thủ) bị bỏ qua; số lượng bỏ qua
    được ghi log và trả về nếu ``return_skipped=True``. ``aggregate``: xem ``possession_to_graph``.
    """
    graphs: list[Data] = []
    skipped = 0
    for row, g in iter_possessions_fast(events, poss):
        d = possession_to_graph(row, g, aggregate=aggregate)
        if d is None:
            skipped += 1
            continue
        graphs.append(d)
    log.info("build_graph_dataset: %d đồ thị, bỏ qua %d possession (không đủ đường chuyền)", len(graphs), skipped)
    return (graphs, skipped) if return_skipped else graphs
