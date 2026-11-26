"""Giá trị Shapley CHÍNH XÁC của từng cầu thủ trong một possession, tính trên mô hình GNN đã huấn luyện.

Trò chơi hợp tác cho một possession có tập cầu thủ N (|N| = n ≤ 11):
  * người chơi  = các đỉnh (cầu thủ) của đồ thị possession;
  * v(S)        = xác suất "possession dẫn đến cú sút" mà GNN dự đoán khi chỉ còn nhóm S ⊆ N;
  * φ_i         = Σ_{S ⊆ N∖{i}} |S|!·(n−|S|−1)!/n! · (v(S ∪ {i}) − v(S)).
Vì n ≤ 11 nên duyệt hết 2^n nhóm con (≤ 2048), KHÔNG lấy mẫu → φ thoả đúng tính hiệu quả
Σ_i φ_i = v(N) − v(∅) (sai số chỉ còn ở mức làm tròn số thực).

Hai cách định nghĩa "chỉ còn nhóm S" (``mode``):
  * ``remove`` – đồ thị con cảm sinh trên S: bỏ đỉnh ngoài S cùng mọi đường chuyền gắn với chúng, rồi
    tính lại những đặc trưng là hàm của tập cầu thủ / tập đường chuyền còn lại (tỉ trọng ``count`` của
    cạnh, và ba đặc trưng mức đồ thị ``n_players``, ``n_passes``, ``pass_completion``). Nếu không tính
    lại, ba đặc trưng này vẫn "tiết lộ" những người đã bị bỏ.
    v(∅): đồ thị rỗng → vector gộp (mean‖max) bằng 0, đưa qua tầng đầu ra cùng ngữ cảnh u đã tính lại
    (n_players = n_passes = pass_completion = 0). Tức là dự đoán của chính mô hình khi chỉ biết bối cảnh.
  * ``mean``   – giữ nguyên cấu trúc; đỉnh ngoài S nhận đặc trưng trung bình của tập train (= 0 sau
    z-score), cạnh có ít nhất một đầu ngoài S nhận đặc trưng cạnh trung bình; u giữ nguyên.
    v(∅): mọi đỉnh và mọi cạnh đều ở mức trung bình.

Lưu ý: v(∅) chỉ dịch mọi φ_i trong cùng một possession đi cùng một lượng (−v(∅)/n), nên KHÔNG đổi thứ
hạng trong possession. Cột ``v_empty`` và ``n_players`` được lưu để đổi đường cơ sở hậu nghiệm bằng
``rebase`` (ví dụ sang tỉ lệ nền của tập train) mà không phải chạy lại mô hình.
"""
from __future__ import annotations

from functools import lru_cache
from math import factorial

import numpy as np
import pandas as pd
import torch
from torch_geometric.data import Data

from ..graphs.possession_graph import EDGE_FEATURES, GRAPH_FEATURES

MODES = ("remove", "mean")
MAX_PLAYERS = 16            # chặn trên an toàn cho 2^n (dữ liệu thật: n ≤ 11)
SHAPLEY_COLUMNS = ["match_id", "possession", "team", "split", "player_id", "phi", "v_single",
                   "n_players", "y", "y_hat", "v_empty"]

_E_COUNT = EDGE_FEATURES.index("count")
_E_COMPL = EDGE_FEATURES.index("completion")
_U_NPASS = GRAPH_FEATURES.index("n_passes")
_U_NPLAY = GRAPH_FEATURES.index("n_players")
_U_COMPL = GRAPH_FEATURES.index("pass_completion")
_NPASS_SCALE, _NPASS_CAP, _NPLAY_SCALE = 30.0, 2.0, 11.0   # khớp possession_graph.possession_to_graph


# --------------------------------------------------------------------------- #
# Lõi tổ hợp: từ bảng v(S) → φ
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=None)
def _tables(n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(mặt nạ [2^n, n] bool, kích thước nhóm [2^n], trọng số Shapley theo kích thước [n])."""
    if not 1 <= n <= MAX_PLAYERS:
        raise ValueError(f"số người chơi phải trong [1, {MAX_PLAYERS}], nhận {n}")
    codes = np.arange(1 << n, dtype=np.int64)
    member = ((codes[:, None] >> np.arange(n)) & 1).astype(bool)
    size = member.sum(1)
    weight = np.array([factorial(s) * factorial(n - s - 1) / factorial(n) for s in range(n)], dtype=np.float64)
    return member, size, weight


def coalition_masks(n: int) -> np.ndarray:
    """Mặt nạ [2^n, n]: dòng k là nhóm có mã nhị phân k (bit i bật ⇔ người chơi i có mặt)."""
    return _tables(n)[0]


def shapley_from_values(v: np.ndarray) -> np.ndarray:
    """φ [n] từ bảng giá trị v [2^n] (chỉ số = mã nhị phân của nhóm). Chính xác, O(n·2^n)."""
    v = np.asarray(v, dtype=np.float64).ravel()
    n = int(round(np.log2(len(v))))
    if len(v) != 1 << n:
        raise ValueError("độ dài v phải là luỹ thừa của 2")
    member, size, weight = _tables(n)
    codes = np.arange(1 << n, dtype=np.int64)
    phi = np.empty(n, dtype=np.float64)
    for i in range(n):
        without = codes[~member[:, i]]                     # các nhóm S không chứa i
        phi[i] = np.sum(weight[size[without]] * (v[without | (1 << i)] - v[without]))
    return phi


def interaction_from_values(v: np.ndarray) -> np.ndarray:
    """Chỉ số tương tác Shapley (Grabisch & Roubens, 1999) cho mọi cặp người chơi, từ bảng v [2^n].

        I_ij = Σ_{S ⊆ N∖{i,j}} |S|!·(n−|S|−2)!/(n−1)! · ( v(S∪{i,j}) − v(S∪{i}) − v(S∪{j}) + v(S) )

    I_ij > 0: có cả hai thì giá trị tăng nhiều hơn tổng mức tăng của từng người (bổ trợ nhau);
    I_ij < 0: hai người thay thế được cho nhau; trò chơi cộng tính cho I_ij = 0 với mọi cặp.
    Trả ma trận đối xứng [n, n], đường chéo = 0. Chính xác, O(n²·2^n)."""
    v = np.asarray(v, dtype=np.float64).ravel()
    n = int(round(np.log2(len(v))))
    if len(v) != 1 << n:
        raise ValueError("độ dài v phải là luỹ thừa của 2")
    out = np.zeros((n, n), dtype=np.float64)
    if n < 2:
        return out
    member, size, _ = _tables(n)
    codes = np.arange(1 << n, dtype=np.int64)
    weight = np.array([factorial(s) * factorial(n - s - 2) / factorial(n - 1) for s in range(n - 1)], dtype=np.float64)
    for i in range(n):
        for j in range(i + 1, n):
            rest = codes[~member[:, i] & ~member[:, j]]     # các nhóm S không chứa i lẫn j
            bi, bj = 1 << i, 1 << j
            delta = v[rest | bi | bj] - v[rest | bi] - v[rest | bj] + v[rest]
            out[i, j] = out[j, i] = np.sum(weight[size[rest]] * delta)
    return out


def efficiency_gap(phi: np.ndarray, v: np.ndarray) -> float:
    """|Σφ − (v(N) − v(∅))| – phải ≈ 0."""
    return float(abs(np.sum(phi) - (v[-1] - v[0])))


# --------------------------------------------------------------------------- #
# Hàm giá trị: chạy GNN trên mọi nhóm con của một đồ thị
# --------------------------------------------------------------------------- #
def _raw_pass_count(g: Data) -> float:
    """Số đường chuyền gốc của possession, khôi phục từ u[n_passes] (= min(n/30, 2)).

    Khi đặc trưng bị cắt ở 2 (n ≥ 60) thì dò số nguyên nhỏ nhất ≥ 60 khiến mọi tỉ trọng cạnh × n là số
    nguyên (tỉ trọng cạnh = số đường chuyền của cạnh / n)."""
    u_np = float(g.u.view(-1)[_U_NPASS])
    if u_np < _NPASS_CAP - 1e-6:
        return max(round(u_np * _NPASS_SCALE), 1)
    share = g.edge_attr[:, _E_COUNT].double().numpy()
    for cand in range(int(_NPASS_CAP * _NPASS_SCALE), 400):
        prod = share * cand
        if np.all(np.abs(prod - np.round(prod)) < 1e-3):
            return float(cand)
    return _NPASS_CAP * _NPASS_SCALE


def _forward(model, x, edge_index, edge_attr, batch, u, n_graphs: int) -> np.ndarray:
    """Xác suất cho ``n_graphs`` đồ thị con (mọi đồ thị con đều có ít nhất một đỉnh)."""
    assert int(batch.max()) == n_graphs - 1
    logits = model(x, edge_index, edge_attr, batch, u)
    return torch.sigmoid(logits.double()).numpy()


@torch.no_grad()
def coalition_values(model, norm: dict, g: Data, mode: str = "remove", chunk: int = 4096) -> np.ndarray:
    """v(S) cho mọi S ⊆ N của đồ thị THÔ ``g`` (chưa chuẩn hoá). Trả mảng float64 [2^n], chỉ số = mã nhóm.

    ``norm``: thống kê z-score lưu trong checkpoint. ``chunk``: số nhóm con mỗi lần chạy mô hình.
    """
    if mode not in MODES:
        raise ValueError(f"mode phải thuộc {MODES}")
    model.eval()
    n, E = g.x.size(0), g.edge_index.size(1)
    member = torch.from_numpy(coalition_masks(n))                         # [K, n]
    K = member.size(0)
    src, dst = g.edge_index
    xn = (g.x - norm["x_mean"]) / norm["x_std"]                           # [n, F]
    u_raw = g.u.view(1, -1)
    v = np.empty(K, dtype=np.float64)

    if mode == "mean":
        en = (g.edge_attr - norm["edge_mean"]) / norm["edge_std"] if E else g.edge_attr
        un = (u_raw - norm["u_mean"]) / norm["u_std"]
        for a in range(0, K, chunk):
            m = member[a:a + chunk]                                       # [k, n]
            k = m.size(0)
            x = (xn.unsqueeze(0) * m.unsqueeze(-1)).reshape(k * n, -1)    # đỉnh vắng → 0 = trung bình train
            off = (torch.arange(k) * n).view(k, 1)
            ei = torch.stack([(src.view(1, E) + off).reshape(-1), (dst.view(1, E) + off).reshape(-1)])
            alive = (m[:, src] & m[:, dst]).unsqueeze(-1)                 # cạnh cần cả hai đầu có mặt
            ea = (en.unsqueeze(0) * alive).reshape(k * E, -1)
            batch = torch.arange(k).repeat_interleave(n)
            v[a:a + k] = _forward(model, x, ei, ea, batch, un.expand(k, -1), k)
        return v

    # ---- mode == "remove": đồ thị con cảm sinh + tính lại đặc trưng phụ thuộc tập cầu thủ ----
    n_pass = _raw_pass_count(g)
    share = g.edge_attr[:, _E_COUNT].double() if E else torch.zeros(0, dtype=torch.double)
    compl = g.edge_attr[:, _E_COMPL].double() if E else torch.zeros(0, dtype=torch.double)

    def context(m: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """(u đã chuẩn hoá [k, U], cạnh còn lại [k, E] bool, tổng tỉ trọng còn lại [k])."""
        alive = m[:, src] & m[:, dst] if E else torch.zeros(m.size(0), 0, dtype=torch.bool)
        kept = (alive * share.view(1, E)).sum(1)                          # Σ tỉ trọng các cạnh còn lại
        done = (alive * (share * compl).view(1, E)).sum(1)
        u = u_raw.repeat(m.size(0), 1)
        u[:, _U_NPLAY] = m.sum(1).float() / _NPLAY_SCALE
        u[:, _U_NPASS] = torch.clamp(kept * n_pass / _NPASS_SCALE, max=_NPASS_CAP).float()
        u[:, _U_COMPL] = torch.where(kept > 0, done / kept.clamp_min(1e-12), torch.zeros_like(kept)).float()
        return (u - norm["u_mean"]) / norm["u_std"], alive, kept

    # v(∅): không còn đỉnh nào → vector gộp = 0, chỉ còn ngữ cảnh u
    u0, _, _ = context(member[:1])
    hidden2 = model.head[0].in_features - u0.size(1)
    v[0] = float(torch.sigmoid(model.head(torch.cat([u0.new_zeros(1, hidden2), u0], 1)).double()).view(-1)[0])

    for a in range(1, K, chunk):
        m = member[a:a + chunk]
        k = m.size(0)
        un, alive, kept = context(m)
        flat = m.reshape(-1)                                              # [k·n] đỉnh được giữ
        new_id = torch.cumsum(flat.long(), 0) - 1
        x = xn.repeat(k, 1)[flat]
        batch = torch.arange(k).repeat_interleave(n)[flat]
        off = (torch.arange(k) * n).view(k, 1)
        ea_raw = g.edge_attr.unsqueeze(0).repeat(k, 1, 1) if E else g.edge_attr.new_zeros(k, 0, g.edge_attr.size(1))
        if E:                                                             # tỉ trọng cạnh tính lại trong nhóm
            ea_raw[:, :, _E_COUNT] = (share.view(1, E) / kept.clamp_min(1e-12).view(k, 1)).float()
        keep_e = alive.reshape(-1)
        ei = torch.stack([new_id[(src.view(1, E) + off).reshape(-1)[keep_e]],
                          new_id[(dst.view(1, E) + off).reshape(-1)[keep_e]]])
        ea = (ea_raw.reshape(k * E, -1)[keep_e] - norm["edge_mean"]) / norm["edge_std"]
        v[a:a + k] = _forward(model, x, ei, ea, batch, un, k)
    return v


def shapley_graph(model, norm: dict, g: Data, mode: str = "remove", chunk: int = 4096) -> dict:
    """Shapley cho một possession. Trả dict: phi [n], v [2^n], v_full, v_empty, v_single [n], gap."""
    v = coalition_values(model, norm, g, mode=mode, chunk=chunk)
    phi = shapley_from_values(v)
    n = len(phi)
    return {"phi": phi, "v": v, "v_full": float(v[-1]), "v_empty": float(v[0]),
            "v_single": v[1 << np.arange(n)], "gap": efficiency_gap(phi, v)}


# --------------------------------------------------------------------------- #
# Bảng kết quả
# --------------------------------------------------------------------------- #
def graph_rows(g: Data, res: dict) -> list[dict]:
    """Một dòng cho mỗi cầu thủ của possession."""
    pids = g.player_ids.tolist()
    y = float(g.y.view(-1)[0])
    return [dict(match_id=int(g.match_id), possession=int(g.possession), team=str(g.team),
                 split=str(getattr(g, "split", "")), player_id=int(p), phi=float(res["phi"][i]),
                 v_single=float(res["v_single"][i]), n_players=len(pids), y=y, y_hat=res["v_full"],
                 v_empty=res["v_empty"]) for i, p in enumerate(pids)]


def rows_to_frame(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=SHAPLEY_COLUMNS)
    for c in ("match_id", "possession", "player_id", "n_players"):
        df[c] = df[c].astype("int64")
    return df


def rebase(df: pd.DataFrame, v_empty_new: float | pd.Series) -> pd.DataFrame:
    """Đổi đường cơ sở v(∅) hậu nghiệm: φ'_i = φ_i + (v(∅) − v'(∅))/n. Thứ hạng trong possession không đổi."""
    out = df.copy()
    new = v_empty_new if np.isscalar(v_empty_new) else np.asarray(v_empty_new, dtype=float)
    out["phi"] = out["phi"] + (out["v_empty"] - new) / out["n_players"]
    out["v_empty"] = new
    return out


def player_match_scores(df: pd.DataFrame, col: str = "phi", name: str = "shap") -> pd.DataFrame:
    """Điểm cầu thủ theo trận: Σ φ qua các possession của cầu thủ trong trận (và số possession tham gia)."""
    out = (df.groupby(["match_id", "team", "player_id"], sort=True)
             .agg(**{f"{name}_raw": (col, "sum"), f"{name}_n_poss": ("possession", "nunique")}).reset_index())
    out["player_id"] = out["player_id"].astype("int64")
    return out
