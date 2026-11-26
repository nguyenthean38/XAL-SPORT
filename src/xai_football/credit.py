"""So sánh các cách ghi công cho cầu thủ: chỉ số chuỗi tấn công (xGChain, xGBuildup), kiểm định ghép cặp,
độ ổn định giữa hai nửa số trận và phép thử xoá cầu thủ.

xGChain / xGBuildup theo mô tả của StatsBomb ("Introducing xGChain and xGBuildup"):
  1. tìm mọi possession mà cầu thủ có tham gia;  2. tìm các cú sút trong những possession đó;
  3. cộng xG của chúng;  4. gán tổng đó cho MỖI cầu thủ tham gia, bất kể tham gia nhiều hay ít.
  xGBuildup = như trên nhưng bỏ cú sút và đường chuyền quyết định (key pass) ra khỏi chuỗi: người sút /
  người kiến tạo chỉ được ghi công nếu còn tham gia ở phần trước đó của pha bóng.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import spearmanr, wilcoxon

KEY = ["match_id", "team", "player_id"]


# --------------------------------------------------------------------------- #
# xGChain / xGBuildup
# --------------------------------------------------------------------------- #
def finishing_mask(g: pd.DataFrame) -> np.ndarray:
    """Đánh dấu "hành động kết thúc" trong một possession (đã sắp theo thời gian, chỉ đội giữ bóng):
    cú sút, đường chuyền quyết định của nó, và chuỗi sự kiện liền ngay trước cú sút của chính người sút
    (nhận bóng → dẫn bóng → sút)."""
    typ = g["type"].to_numpy(dtype=object)
    pid = g["player_id"].to_numpy(dtype=np.float64)
    ids = g["id"].to_numpy(dtype=object)
    fin = typ == "Shot"
    key_ids = set(g.loc[fin, "shot_key_pass_id"].dropna().tolist())
    for col in ("pass_shot_assist", "pass_goal_assist"):
        if col in g:
            fin |= g[col].fillna(False).astype(bool).to_numpy() & (typ == "Pass")
    if key_ids:
        fin |= np.isin(ids, list(key_ids))
    for k in np.flatnonzero(typ == "Shot"):
        j = k - 1
        while j >= 0 and pid[j] == pid[k] and typ[j] != "Shot":
            fin[j] = True
            j -= 1
    return fin


def chain_scores(events: pd.DataFrame) -> pd.DataFrame:
    """xGChain và xGBuildup cho từng (match_id, team, player_id). Dùng toàn bộ possession của trận
    (kể cả phần sau cú sút đầu tiên); xG của possession = tổng xG các cú sút của đội giữ bóng."""
    ev = events[(events["team"] == events["possession_team"]) & events["player_id"].notna()]
    ev = ev.sort_values(["match_id", "possession", "period", "timestamp", "index"], kind="mergesort")
    shots = ev[ev["type"] == "Shot"]
    xg = shots.groupby(["match_id", "possession"])["shot_statsbomb_xg"].sum()
    rows = []
    for (mid, poss), g in ev.groupby(["match_id", "possession"], sort=False):
        total = float(xg.get((mid, poss), 0.0))
        if total <= 0:
            continue
        team = g["team"].iloc[0]
        pid = g["player_id"].to_numpy(dtype=np.float64).astype(np.int64)
        build = set(pid[~finishing_mask(g)].tolist())
        for p in set(pid.tolist()):
            rows.append((int(mid), team, int(p), total, total if p in build else 0.0))
    df = pd.DataFrame(rows, columns=[*KEY, "xgchain", "xgbuildup"])
    return df.groupby(KEY, sort=True)[["xgchain", "xgbuildup"]].sum().reset_index()


# --------------------------------------------------------------------------- #
# Tương quan theo (trận, đội) và kiểm định ghép cặp
# --------------------------------------------------------------------------- #
def per_team_rho(df: pd.DataFrame, a: str, b: str, min_players: int = 5) -> pd.Series:
    """Spearman(a, b) cho từng (trận, đội)."""
    out = {}
    for key, g in df.groupby(["match_id", "team"]):
        g = g[[a, b]].dropna()
        if len(g) >= min_players and g[a].std() > 0 and g[b].std() > 0:
            out[key] = spearmanr(g[a], g[b]).correlation
    return pd.Series(out, dtype=float)


def paired_test(r1: pd.Series, r2: pd.Series, n_boot: int = 2000, seed: int = 42) -> dict:
    """So sánh ghép cặp hai dãy Spearman theo (trận, đội): hiệu trung bình (r1 − r2), CI bootstrap 95%, Wilcoxon p."""
    idx = r1.index.intersection(r2.index)
    d = (r1.loc[idx] - r2.loc[idx]).to_numpy()
    if len(d) == 0:
        return {"diff_mean": np.nan, "ci_low": np.nan, "ci_high": np.nan, "wilcoxon_p": np.nan, "n_pairs": 0}
    rng = np.random.default_rng(seed)
    boots = rng.choice(d, size=(n_boot, len(d)), replace=True).mean(1)
    try:
        p = float(wilcoxon(d).pvalue) if np.any(d != 0) else 1.0
    except ValueError:
        p = float("nan")
    return {"diff_mean": float(d.mean()), "ci_low": float(np.percentile(boots, 2.5)),
            "ci_high": float(np.percentile(boots, 97.5)), "wilcoxon_p": p, "n_pairs": int(len(d))}


# --------------------------------------------------------------------------- #
# Độ ổn định: nửa số trận lẻ so với nửa số trận chẵn
# --------------------------------------------------------------------------- #
def split_half_stability(df: pd.DataFrame, cols: list[str], min_matches: int = 4, per90=True,
                         n_boot: int = 2000, seed: int = 42) -> pd.DataFrame:
    """Với cầu thủ có ≥ ``min_matches`` trận: xếp các trận theo match_id, tính điểm trung bình ở trận thứ
    1, 3, 5, … và ở trận thứ 2, 4, 6, …; trả Spearman giữa hai nửa trên toàn bộ cầu thủ (CI bootstrap theo cầu thủ).
    ``per90``: chia điểm cho số phút × 90 trước khi lấy trung bình (điểm cộng dồn phụ thuộc thời gian thi đấu).
    Nhận ``True`` / ``False`` cho mọi cột, hoặc một tập tên cột: chỉ các cột đó được quy về 90 phút. Chỉ điểm CỘNG DỒN
    (tổng qua possession / hành động) mới nên quy về 90 phút; điểm đã chuẩn hoá min-max trong đội hoặc centrality
    thì không, vì chia một số đã chuẩn hoá cho số phút làm méo thứ hạng."""
    per90_cols = set(cols) if per90 is True else set() if per90 is False else set(per90)
    d = df.sort_values(["player_id", "match_id"]).copy()
    d["k"] = d.groupby("player_id").cumcount()
    d["n"] = d.groupby("player_id")["match_id"].transform("size")
    d = d[d["n"] >= min_matches]
    rng = np.random.default_rng(seed)
    rows = []
    for c in cols:
        use90 = c in per90_cols and "minutes" in d
        val = d[c] * 90.0 / d["minutes"].clip(lower=1.0) if use90 else d[c]
        t = d.assign(v=val)
        odd = t[t.k % 2 == 0].groupby("player_id")["v"].mean()
        even = t[t.k % 2 == 1].groupby("player_id")["v"].mean()
        both = pd.concat([odd, even], axis=1, keys=["a", "b"]).dropna()
        rho = spearmanr(both.a, both.b).correlation if len(both) > 2 else np.nan
        a, b = both.a.to_numpy(), both.b.to_numpy()
        bs = []
        for _ in range(n_boot if len(both) > 2 else 0):
            i = rng.integers(0, len(both), len(both))
            if np.std(a[i]) > 0 and np.std(b[i]) > 0:
                bs.append(spearmanr(a[i], b[i]).correlation)
        rows.append({"column": c, "rho_split_half": float(rho), "ci_low": float(np.percentile(bs, 2.5)) if bs else np.nan,
                     "ci_high": float(np.percentile(bs, 97.5)) if bs else np.nan, "n_players": int(len(both)),
                     "per90": bool(use90)})
    return pd.DataFrame(rows)


def _halves(df: pd.DataFrame, col: str, min_matches: int, per90: bool) -> pd.DataFrame:
    """Điểm trung bình của mỗi cầu thủ ở các trận thứ lẻ (a) và thứ chẵn (b), cầu thủ có ≥ ``min_matches`` trận."""
    d = df.sort_values(["player_id", "match_id"]).copy()
    d["k"] = d.groupby("player_id").cumcount()
    d["n"] = d.groupby("player_id")["match_id"].transform("size")
    d = d[d["n"] >= min_matches]
    d["v"] = d[col] * 90.0 / d["minutes"].clip(lower=1.0) if per90 else d[col]
    odd = d[d.k % 2 == 0].groupby("player_id")["v"].mean()
    even = d[d.k % 2 == 1].groupby("player_id")["v"].mean()
    return pd.concat([odd, even], axis=1, keys=["a", "b"]).dropna()


def stability_difference(df: pd.DataFrame, col_a: str, col_b: str, per90_a: bool = True, per90_b: bool = True,
                         min_matches: int = 4, n_boot: int = 2000, seed: int = 42) -> dict:
    """Hiệu độ ổn định hai nửa (col_a − col_b) trên CÙNG tập cầu thủ, CI bootstrap 95% lấy mẫu lại theo cầu thủ
    (ghép cặp: mỗi lần lấy mẫu dùng chung chỉ số cầu thủ cho cả hai cách chấm). ``p_boot`` = tỉ lệ hai phía các lần
    bootstrap có hiệu trái dấu với hiệu quan sát."""
    ha, hb = _halves(df, col_a, min_matches, per90_a), _halves(df, col_b, min_matches, per90_b)
    idx = ha.index.intersection(hb.index)
    a, b = ha.loc[idx].to_numpy(), hb.loc[idx].to_numpy()
    obs = spearmanr(a[:, 0], a[:, 1]).correlation - spearmanr(b[:, 0], b[:, 1]).correlation
    rng = np.random.default_rng(seed)
    diffs = []
    for _ in range(n_boot):
        i = rng.integers(0, len(idx), len(idx))
        if min(np.std(a[i, 0]), np.std(a[i, 1]), np.std(b[i, 0]), np.std(b[i, 1])) > 0:
            diffs.append(spearmanr(a[i, 0], a[i, 1]).correlation - spearmanr(b[i, 0], b[i, 1]).correlation)
    diffs = np.asarray(diffs)
    p = float(min(1.0, 2 * min((diffs <= 0).mean(), (diffs >= 0).mean()))) if len(diffs) else float("nan")
    return {"diff": float(obs), "ci_low": float(np.percentile(diffs, 2.5)), "ci_high": float(np.percentile(diffs, 97.5)),
            "p_boot": p, "n_players": int(len(idx))}


# --------------------------------------------------------------------------- #
# Phép thử xoá cầu thủ
# --------------------------------------------------------------------------- #
def deletion_drops(v: np.ndarray, scores: dict[str, np.ndarray], k: int) -> dict[str, float]:
    """Mức giảm v(N) − v(N ∖ T) khi bỏ k cầu thủ, với T chọn theo từng cách xếp hạng.

    ``v`` [2^n]: bảng giá trị của possession. ``scores``: tên cách → điểm [n] (cao = quan trọng).
    Thêm ba mốc: ``random`` = kỳ vọng chính xác khi chọn T ngẫu nhiên (trung bình trên mọi tập k phần tử),
    ``oracle`` = mức giảm lớn nhất có thể, ``least_<tên>`` = bỏ k người điểm THẤP nhất theo cách đó."""
    from itertools import combinations

    n = int(round(np.log2(len(v))))
    full = (1 << n) - 1
    drop = lambda T: float(v[full] - v[full & ~sum(1 << int(i) for i in T)])
    all_drops = [drop(T) for T in combinations(range(n), k)]
    out = {"random": float(np.mean(all_drops)), "oracle": float(np.max(all_drops))}
    for name, s in scores.items():
        order = np.argsort(-np.asarray(s, dtype=float), kind="stable")
        out[name] = drop(order[:k])
        out[f"least_{name}"] = drop(order[::-1][:k])
    return out
