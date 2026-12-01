"""Giá trị Shapley GIỚI HẠN theo mạng chuyền bóng, lấy ý tưởng của Cefis, Metulini & Carpita (2026, Computational Statistics 41:106).

Công thức (2)–(3) của bài: φ_i^R = Σ_{C ∈ C_i} w_i(C) [v(C ∪ {i}) − v(C)], với C_i là các nhóm C mà C ∪ {i} "tương thích" với mạng chuyền
bóng, và trọng số Shapley |C|!(n − |C| − 1)!/n! được chuẩn hoá lại trên C_i cho tổng bằng 1.

Đây KHÔNG phải tái lập bài báo: ở bài, nhóm được quan sát trên cả mùa của một đội và v là xGA từ XGBoost; ở đây trò chơi là một pha bóng, v là
dự đoán của GNN, và "tương thích" nghĩa là C ∪ {i} liên thông qua các đường chuyền của pha bóng (không xét chiều, bỏ cạnh tự thân)."""
from __future__ import annotations

from functools import lru_cache

import numpy as np

from .benchmark import _layers
from .shapley import _tables


def connected_masks(n: int, edge_index: np.ndarray) -> np.ndarray:
    """Bool [2^n]: nhóm (khác rỗng) có liên thông qua các cạnh giữa các thành viên không. Nhóm một người luôn liên thông."""
    adj = np.zeros(n, dtype=np.int64)
    for s, d in edge_index.T:
        if s != d:
            adj[s] |= 1 << int(d)
            adj[d] |= 1 << int(s)
    ok = np.zeros(1 << n, dtype=bool)
    _, layers = _layers(n)
    ok[layers[0][0]] = True
    bits = 1 << np.arange(n)
    for codes, pred in layers[1:]:
        removed = codes[:, None] & ~pred                       # bit của người được bớt ra
        who = np.searchsorted(bits, removed)
        ok[codes] = (ok[pred] & ((adj[who] & pred) != 0)).any(1)   # đồ thị liên thông luôn có một đỉnh bớt ra mà vẫn liên thông
    return ok


def restricted_shapley(v: np.ndarray, connected: np.ndarray) -> np.ndarray:
    """φ^R [n] theo công thức (2)–(3) của Cefis et al. (2026), C_i = {C ⊆ N∖{i} : C ∪ {i} liên thông}."""
    v = np.asarray(v, dtype=np.float64)
    n = int(round(np.log2(len(v))))
    member, size, weight = _tables(n)
    codes = np.arange(1 << n, dtype=np.int64)
    out = np.empty(n)
    for i in range(n):
        C = codes[~member[:, i]]
        C = C[connected[C | (1 << i)]]
        w = weight[size[C]]
        out[i] = np.sum(w * (v[C | (1 << i)] - v[C])) / np.sum(w)
    return out


# --------------------------------------------------------------------------- #
# Giá trị HN (Hamiache & Navarro) dùng trong GStarX (Zhang, Liu, Shah & Sun, NeurIPS 2022, mục 4.1, thuật toán 1 và 2)
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=4096)
def _hn_limit_rows(n: int, edges: tuple, tau: float) -> np.ndarray:
    """n dòng đầu (các nhóm một người) của ma trận giới hạn H^∞, cột = mã nhóm 1 … 2^n − 1. Chỉ phụ thuộc cấu trúc đồ thị."""
    adj = [0] * n
    for s, d in edges:
        adj[s] |= 1 << d
        adj[d] |= 1 << s
    K = (1 << n) - 1
    H = np.zeros((K, K))
    for S in range(1, K + 1):
        # thành phần liên thông chứa người có chỉ số nhỏ nhất của S
        comp, frontier = S & -S, S & -S
        while frontier:
            nb = 0
            for i in range(n):
                if frontier >> i & 1:
                    nb |= adj[i]
            frontier = nb & S & ~comp
            comp |= frontier
        if comp == S:                                              # |S/G| = 1: phương trình (6)
            H[S - 1, S - 1] = 1.0
            nb = 0
            for i in range(n):
                if S >> i & 1:
                    nb |= adj[i]
            nb &= ~S
            for j in range(n):
                if nb >> j & 1:                                    # + τ [v(S ∪ j) − v(S) − v({j})]
                    H[S - 1, (S | 1 << j) - 1] += tau
                    H[S - 1, S - 1] -= tau
                    H[S - 1, (1 << j) - 1] -= tau
        else:                                                      # phương trình (7): tổng các thành phần (mã nhỏ hơn nên đã có dòng)
            H[S - 1] = H[comp - 1] + H[(S & ~comp) - 1]
    for _ in range(60):
        H2 = H @ H
        if np.abs(H2 - H).max() < 1e-12:
            return H2[[(1 << i) - 1 for i in range(n)]]
        H = H2
    raise RuntimeError("giá trị HN chưa hội tụ")


def hn_value(v: np.ndarray, edge_index: np.ndarray, tau_scale: float = 1.0) -> np.ndarray:
    """φ_i = ṽ({i}) [n] của trò chơi v [2^n] (v đã trừ kỳ vọng f⁰ như phương trình (8); v(∅) không được dùng). τ = tau_scale / n."""
    n = int(round(np.log2(len(v))))
    edges = tuple(sorted({(min(int(s), int(d)), max(int(s), int(d))) for s, d in edge_index.T if s != d}))
    return _hn_limit_rows(n, edges, tau_scale / n) @ np.asarray(v, dtype=np.float64)[1:]
