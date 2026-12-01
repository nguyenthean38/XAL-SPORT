"""Kiểm số bằng đường tính ĐỘC LẬP: không dùng bảng v(S), không dùng hàm Shapley / đường cong của dự án.

  1. Nạp checkpoint GAT seed 42, tự che cầu thủ rồi gọi thẳng mô hình, tính Shapley theo định nghĩa HOÁN VỊ, so với φ đã lưu.
  2. Tự tính Deletion / Insertion AUC (lớp được dự đoán) bằng các lần gọi mô hình trực tiếp, theo điểm đã lưu của từng phương pháp, so với
     metrics_per_graph.parquet.
  3. Tự tính lại trung bình toàn bộ 7.475 pha bóng và CI bootstrap theo trận (seed khác, 5.000 lần) từ bảng từng pha bóng.
  4. Shapley giới hạn: tự liệt kê nhóm liên thông bằng networkx trên mẫu pha bóng, so với bước 24.
  5. Đối chiếu các số chính ghi trong ba file Word với file kết quả.

Dùng: python -X utf8 scripts/tools/verify_numbers.py [--n 150]"""
import argparse
import json
import re
import sys
from itertools import combinations, permutations
from math import factorial
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from xai_football.models.gnn import GraphClassifier  # noqa: E402  (chỉ kiến trúc mạng; mọi phần che và tính toán viết lại ở đây)

torch.set_num_threads(2)
W = ROOT / "outputs" / "wc2022"
P = W / "explainer_benchmark"
FAIL = []


def check(name, val, tol, extra=""):
    ok = bool(np.isfinite(val) and abs(val) <= tol)
    print(f"  [{'ĐẠT ' if ok else 'LỆCH'}] {name}: {val:.2e} (ngưỡng {tol:.0e}) {extra}")
    if not ok:
        FAIL.append(name)


def prob(model, norm, g, keep, mode):
    """Xác suất khi chỉ còn các cầu thủ ``keep``; mode "mean": đỉnh / cạnh vắng = trung bình train; "remove": xem explain/shapley.py."""
    n = g.x.size(0)
    k = torch.zeros(n, dtype=torch.bool); k[list(keep)] = True
    s, d = g.edge_index
    zx = (g.x - norm["x_mean"]) / norm["x_std"]
    alive = k[s] & k[d]
    if mode == "mean":
        x = torch.where(k[:, None], zx, torch.zeros_like(zx))
        ze = (g.edge_attr - norm["edge_mean"]) / norm["edge_std"]
        ea = torch.where(alive[:, None], ze, torch.zeros_like(ze))
        u = (g.u.view(1, -1) - norm["u_mean"]) / norm["u_std"]
        with torch.no_grad():
            return float(torch.sigmoid(model(x, g.edge_index, ea, torch.zeros(n, dtype=torch.long), u).double()))
    raise NotImplementedError


def area(c):
    c = np.asarray(c)
    return float(((c[1:] + c[:-1]) / 2).mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=150)
    a = ap.parse_args()
    ck = torch.load(ROOT / "outputs/models/gat_seed42.pt", map_location="cpu", weights_only=False)
    model = GraphClassifier(**ck["hparams"]); model.load_state_dict(ck["state_dict"]); model.eval()
    norm = ck["norm"]
    graphs = [g for s in ("train", "val", "test") for g in torch.load(ROOT / f"data/processed_wc2022/graphs/{s}.pt", weights_only=False)]
    rng = np.random.default_rng(20261201)
    sc = pd.read_parquet(P / "player_scores.parquet")
    by = {k: g.sort_values("node") for k, g in sc.groupby(["match_id", "possession"])}
    mt = pd.read_parquet(P / "metrics_per_graph.parquet")
    mi = mt[(mt["mode"] == "mean") & (mt.target == "pred")].set_index(["match_id", "possession", "method"])

    print("1. Shapley theo định nghĩa hoán vị (n ≤ 6), gọi thẳng mô hình")
    small = [g for g in graphs if 2 <= g.x.size(0) <= 6]
    pick = [small[i] for i in rng.choice(len(small), a.n, replace=False)]
    err = gap = 0.0
    for g in pick:
        n = g.x.size(0); cache = {}

        def v(S):
            if S not in cache:
                cache[S] = prob(model, norm, g, S, "mean")
            return cache[S]

        phi = np.zeros(n)
        for pi in permutations(range(n)):
            S = frozenset()
            for i in pi:
                phi[i] += v(S | {i}) - v(S); S = S | {i}
        phi /= factorial(n)
        st = by[(int(g.match_id), int(g.possession))].shapley.to_numpy()
        err = max(err, float(np.abs(phi - st).max())); gap = max(gap, abs(st.sum() - (v(frozenset(range(n))) - v(frozenset()))))
    check(f"φ hoán vị so với φ đã lưu ({a.n} pha bóng)", err, 1e-5)
    check("Σφ so với v(N) − v(∅) gọi trực tiếp", gap, 1e-5)

    print("2. Deletion / Insertion AUC gọi thẳng mô hình (lớp được dự đoán, thay bằng trung bình)")
    big = [g for g in graphs if g.x.size(0) >= 3]
    pick = [big[i] for i in rng.choice(len(big), a.n, replace=False)]
    meth = ["shapley", "gnnexplainer", "gnnexplainer_n", "ig"]
    e1 = {m: 0.0 for m in meth}
    for g in pick:
        k, n = (int(g.match_id), int(g.possession)), g.x.size(0)
        t = by[k]
        p0 = prob(model, norm, g, range(n), "mean")
        cls = p0 >= 0.5
        for m in meth:
            s = t[m].to_numpy().copy()
            if not cls and m in ("shapley", "ig"):
                s = -s
            order = sorted(range(n), key=lambda i: (-s[i], i))
            f = lambda S: (lambda q: q if cls else 1 - q)(prob(model, norm, g, S, "mean"))
            dele = [f(order[j:]) for j in range(n + 1)]
            ins = [f(order[:j]) for j in range(n + 1)]
            e1[m] = max(e1[m], abs(area(dele) - mi.loc[(*k, m), "deletion_auc"]), abs(area(ins) - mi.loc[(*k, m), "insertion_auc"]))
    for m in meth:
        check(f"{m}: AUC từng pha bóng so với bước 22", e1[m], 1e-5)

    print("3. Tính lại trung bình và khoảng tin cậy từ bảng từng pha bóng (bootstrap 5.000 lần, seed khác)")
    b = pd.read_csv(P / "benchmark.csv")
    b = b[b.subset == "mọi pha bóng"].set_index(["mode", "target", "metric", "method"])
    for mode in ("mean", "remove"):
        d = mt[(mt["mode"] == mode) & (mt.target == "pred")]
        w = d.pivot(index=["match_id", "possession"], columns="method", values="deletion_auc")
        for m in ("shapley", "gnnexplainer", "gnnexplainer_n", "ig", "random", "best"):
            check(f"{mode}: trung bình Deletion AUC {m}", float(w[m].mean() - b.loc[(mode, "pred", "deletion_auc", m), "mean"]), 1e-12)
        x = (w.gnnexplainer_n - w.shapley).groupby(level=0).agg(["sum", "count"]).to_numpy()
        ix = np.random.default_rng(7).integers(0, len(x), (5000, len(x)))
        bt = x[ix, 0].sum(1) / x[ix, 1].sum(1)
        lo, hi = np.percentile(bt, [2.5, 97.5])
        r = b.loc[(mode, "pred", "deletion_auc", "gnnexplainer_n")]
        check(f"{mode}: cận CI của hiệu GNNExplainer đỉnh − Shapley", max(abs(lo + r.diff_ci_high), abs(hi + r.diff_ci_low)), 5e-4, f"[{lo:.4f}; {hi:.4f}]")

    ex = W / "extra_comparators"
    if (ex / "player_possession_restricted.parquet").exists():
        print("4. Shapley giới hạn: liệt kê nhóm liên thông bằng networkx")
        rr = {k: g.set_index("player_id").restricted for k, g in pd.read_parquet(ex / "player_possession_restricted.parquet").groupby(["match_id", "possession"])}
        z = np.load(W / "full_test/v_tables_mean.npz")
        pos = {(int(m), int(p)): i for i, (m, p) in enumerate(zip(z["match_id"], z["possession"]))}
        V, off = z["v"], z["offsets"]
        e4 = 0.0
        pick = [g for g in graphs if 3 <= g.x.size(0) <= 6]
        for g in [pick[i] for i in rng.choice(len(pick), a.n, replace=False)]:
            k, n = (int(g.match_id), int(g.possession)), g.x.size(0)
            v = V[off[pos[k]]:off[pos[k] + 1]]
            G = nx.Graph(); G.add_nodes_from(range(n)); G.add_edges_from((int(s), int(d)) for s, d in g.edge_index.numpy().T if s != d)
            code = lambda S: sum(1 << i for i in S)
            for i in range(n):
                num = den = 0.0
                for c in range(n):
                    for C in combinations([j for j in range(n) if j != i], c):
                        if nx.is_connected(G.subgraph([*C, i])):
                            q = factorial(c) * factorial(n - c - 1) / factorial(n)
                            num += q * (v[code([*C, i])] - v[code(C)]); den += q
                e4 = max(e4, abs(num / den - rr[k].loc[int(g.player_ids[i])]))
        check("φ giới hạn so với bước 24", e4, 1e-9)

    print("5. Số trong Word so với file kết quả")
    from docx import Document
    fm = lambda v: f"{v:.3f}"
    key = {f"Deletion AUC {m}": fm(b.loc[("mean", "pred", "deletion_auc", m), "mean"]) for m in ("shapley", "gnnexplainer", "gnnexplainer_n", "ig", "random", "best")}
    key |= {f"Insertion AUC {m}": fm(b.loc[("mean", "pred", "insertion_auc", m), "mean"]) for m in ("shapley", "gnnexplainer", "gnnexplainer_n", "ig")}
    key |= {f"Deletion AUC (xoá hẳn) {m}": fm(b.loc[("remove", "pred", "deletion_auc", m), "mean"]) for m in ("shapley", "gnnexplainer", "gnnexplainer_n")}
    iv = pd.read_csv(W / "indicator_value/discrimination.csv").set_index("column").discrimination
    key |= {"độ phân biệt Shapley": fm(iv["shap"]), "độ phân biệt xG+xA": fm(iv["xg_xa"])}
    if (ex / "player_level.csv").exists():
        q = pd.read_csv(ex / "player_level.csv").set_index("column")
        rb = pd.read_csv(ex / "restricted_benchmark.csv")
        rb = rb[(rb["mode"] == "mean") & (rb.target == "pred") & (rb.metric == "deletion_auc")].set_index("method")["mean"]
        key |= {"ổn định GNNExplainer đỉnh": fm(q.stability["gnnexplainer_n"]), "ổn định IG": fm(q.stability["ig"]), "Deletion AUC giới hạn": fm(rb["restricted"])}
    for f in ("BaoCaoTienDo_01-12-2026.docx", "BaoCaoTongKet_XAI_GNN.docx"):
        d = Document(ROOT / f)
        t = "\n".join([p.text for p in d.paragraphs] + [c.text for x in d.tables for r in x.rows for c in r.cells])
        nums = set(re.findall(r"\d\.\d{3}", t))
        miss = [f"{k}={v}" for k, v in key.items() if v not in nums]
        print(f"  [{'ĐẠT ' if not miss else 'LỆCH'}] {f}: {len(key) - len(miss)}/{len(key)} số chính có trong văn bản", miss)
        if miss:
            FAIL.append(f)
    print("\nKẾT LUẬN:", "mọi phép kiểm đều đạt" if not FAIL else f"KHÔNG ĐẠT: {FAIL}")
    sys.exit(bool(FAIL))


if __name__ == "__main__":
    main()
