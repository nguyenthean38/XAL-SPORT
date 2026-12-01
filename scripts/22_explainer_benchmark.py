"""Bước 22: so sánh các PHƯƠNG PHÁP GIẢI THÍCH trên cùng một mô hình, theo các độ đo có sẵn trong tài liệu.

Câu hỏi: "giải thích bằng GNNExplainer và giải thích bằng giá trị Shapley thì cái nào tốt hơn, tốt hơn trên độ đo nào?"
Mô hình được giải thích giữ nguyên: GAT seed 42 học trên Euro 2024, áp sang 64 trận World Cup 2022. KHÔNG huấn luyện GNN.

Các phương pháp (đều cho mỗi cầu thủ của mỗi pha bóng một điểm):
  shapley        giá trị Shapley chính xác, hàm giá trị "mean" (đã chọn trên val Euro, không đổi ở đây)
  gnnexplainer   GNNExplainer (Ying et al., 2019): trọng số cạnh, cộng về hai đầu cạnh (cách của bước 12)
  gnnexplainer_max / gnnexplainer_mean   hai cách quy cạnh về cầu thủ khác, để kết luận không phụ thuộc phép cộng
  gnnexplainer_n GNNExplainer có mặt nạ ĐỈNH (node_mask_type = object): điểm cầu thủ do chính phương pháp sinh ra, không phải quy
                 từ cạnh. Siêu tham số dò riêng trên val Euro (--stage tune), theo đúng độ đo dùng để so sánh
  ig             Integrated Gradients (Sundararajan et al., 2017), mốc = đỉnh / cạnh trung bình (đúng v(∅) của Shapley)
  solo, loo      "một mình" v({i}) − v(∅) và bỏ-một-người v(N) − v(N∖i)

Độ đo, ở mức cầu thủ:
  A. Deletion / insertion AUC (Petsiuk et al., 2018, mục 4.1) và AOPC (Samek et al., 2017, phương trình 11): bỏ (thêm) dần từng
     cầu thủ theo thứ tự điểm giảm dần, trên TOÀN BỘ đường cong. Kèm mốc ngẫu nhiên (kỳ vọng chính xác) và mốc tốt nhất có thể.
  B. Fidelity+ / Fidelity− ở mức cầu thủ (Yuan et al., 2022; Amara et al., 2022): có dấu và không dấu.
  C. Cả A và B đo bằng HAI cách bỏ cầu thủ: "mean" (cách Shapley được tính) và "remove" (xoá hẳn đỉnh, Shapley KHÔNG được tính
     trên cách này) để kiểm tra kết quả có phải do cùng hàm giá trị không.
     Và theo HAI đích: "pred" = xác suất của LỚP MÔ HÌNH DỰ ĐOÁN (đúng định nghĩa của Petsiuk et al.; GNNExplainer của PyG cũng
     giải thích lớp được dự đoán, tức lớp "không sút" khi ŷ < 0,5) và "shot" = xác suất có sút (đích của bài toán chia công).
     Với "pred" và ŷ < 0,5: v được thay bằng 1 − v và điểm có dấu (shapley, ig, solo, loo) đổi dấu. "pred" là đích CHÍNH,
     chốt trước khi chạy vì nó khớp định nghĩa trong bài và khớp đích mà GNNExplainer tối ưu.
  D. Sân nhà của GNNExplainer: xoá / giữ 30% CẠNH; điểm cầu thủ của Shapley / IG quy ngược về cạnh (trung bình hai đầu).
  E. Ổn định: điểm khi khởi tạo lại (seed khác) và khi thêm nhiễu nhỏ vào đặc trưng đỉnh (Agarwal et al., 2023), mẫu pha bóng.

Khoảng tin cậy 95%: bootstrap theo trận (64 trận), hiệu ghép cặp với Shapley trên cùng lần lấy mẫu.

Dùng: python -X utf8 scripts/22_explainer_benchmark.py --stage values|tune|scores|metrics|edges|stability|report
      Lặp lại trên GAT seed khác (kiểm tra kết luận có phụ thuộc lần huấn luyện không): thêm --model-seed 43 (44), giai đoạn
      values → edgemask → tune → scores → metrics → report; GNNExplainer mặt nạ đỉnh được dò lại riêng cho từng mô hình.
Đầu ra: outputs/wc2022/explainer_benchmark/ (seed khác: explainer_benchmark_seed43/ …)
"""
import argparse
import itertools
import json
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve, set_seed  # noqa: E402
from xai_football.explain.benchmark import (aopc, auc, curve_bounds, fidelity_players, integrated_gradients,  # noqa: E402
                                            node_mask_batch, removal_curves, topk_players)
from xai_football.explain.gnn_explainer import build_explainer, explain_batch  # noqa: E402
from xai_football.explain.metrics import fidelity, normalise_mask, random_fidelity  # noqa: E402
from xai_football.explain.shapley import coalition_values, shapley_from_values  # noqa: E402
from xai_football.models.gnn import apply_norm, load_model  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("benchmark")
PKEY = ["match_id", "possession"]
MODES = ("mean", "remove")
TARGETS = ("pred", "shot")
SIGNED = {"shapley", "ig", "solo", "loo"}
METHODS = ["shapley", "gnnexplainer", "gnnexplainer_max", "gnnexplainer_mean", "gnnexplainer_n", "ig", "solo", "loo"]


def load_graphs(proc: Path) -> list:
    out = []
    for s in ("train", "val", "test"):
        for g in torch.load(proc / "graphs" / f"{s}.pt", weights_only=False):
            g.split = s
            out.append(g)
    return out


def key_of(g) -> tuple[int, int]:
    return int(g.match_id), int(g.possession)


class Tables:
    """Bảng v(S) của mọi pha bóng, theo thứ tự đồ thị."""

    def __init__(self, path: Path):
        z = np.load(path)
        self.v, self.off = z["v"], z["offsets"]
        self.index = {(int(m), int(p)): i for i, (m, p) in enumerate(zip(z["match_id"], z["possession"]))}

    def __getitem__(self, key):
        i = self.index[key]
        return self.v[self.off[i]:self.off[i + 1]]


# --------------------------------------------------------------------------- #
def build_values(C, mode: str) -> float:
    vs, off, t0 = [], [0], time.time()
    for i, g in enumerate(C.graphs):
        v = coalition_values(C.model, C.norm, g, mode=mode)
        vs.append(v); off.append(off[-1] + len(v))
        if (i + 1) % 3000 == 0:
            log.info("[%s] %d/%d, %.0f s", mode, i + 1, len(C.graphs), time.time() - t0)
    np.savez_compressed(C.dir / f"v_tables_{mode}.npz", v=np.concatenate(vs), offsets=np.asarray(off),
                        match_id=[int(g.match_id) for g in C.graphs], possession=[int(g.possession) for g in C.graphs])
    return time.time() - t0


def stage_values(C):
    """Bảng v(S) của cả 9.293 pha bóng. Seed 42: chỉ cách "remove" (bảng "mean" đã có ở bước 18). Seed khác: cả hai cách."""
    if C.model_seed == 42:
        sec = build_values(C, "remove")
        old = pd.read_parquet(C.out / "shapley" / "player_shapley_remove.parquet").drop_duplicates(PKEY).set_index(PKEY)
        T = Tables(C.dir / "v_tables_remove.npz")
        gap = max(abs(float(T[key_of(g)][-1]) - float(old.loc[key_of(g), "y_hat"])) for g in C.graphs)
        gap0 = max(abs(float(T[key_of(g)][0]) - float(old.loc[key_of(g), "v_empty"])) for g in C.graphs)
        json.dump({"max_diff_v_full_vs_step11": gap, "max_diff_v_empty_vs_step11": gap0, "seconds": sec}, open(C.dir / "checks_values.json", "w"))
        assert max(gap, gap0) < 1e-9
        return
    sec = {m: build_values(C, m) for m in MODES}
    pr = pd.read_csv(C.out / "full_test" / "predictions.csv").set_index(PKEY)[f"gat_{C.model_seed}"]
    gaps = {}
    for m in MODES:
        T = Tables(C.dir / f"v_tables_{m}.npz")
        gaps[m] = max(abs(float(T[key_of(g)][-1]) - float(pr.loc[key_of(g)])) for g in C.graphs)
    json.dump({"max_diff_v_full_vs_step18_predictions": gaps, "seconds": sec}, open(C.dir / "checks_values.json", "w"))
    log.info("v(N) lệch so với ŷ bước 18: %s", gaps)
    assert max(gaps.values()) < 1e-6


def stage_edgemask(C):
    """Seed khác 42: GNNExplainer mức cạnh trên mô hình đó, cùng siêu tham số và cùng cách chạy theo lô đã sửa của bước 08."""
    assert C.model_seed != 42, "seed 42 dùng mask đã lưu ở bước 08"
    info = json.load(open(C.out_s / "explanations" / "run_info_gat.json", encoding="utf-8"))
    ex = build_explainer(C.model, epochs=info["epochs"], lr=info["lr"], edge_size=info["edge_size"])
    t0, rows = time.time(), []
    with torch.enable_grad():
        for a in range(0, len(C.graphs), 1024):
            masks, _ = explain_batch(ex, C.norm_graphs[a:a + 1024], 64, seed=C.seed + a)
            for g, m in zip(C.graphs[a:a + 1024], masks):
                w = normalise_mask(m).numpy()
                rows.extend((*key_of(g), float(x)) for x in w)
            log.info("mask cạnh %d/%d, %.0f s", min(a + 1024, len(C.graphs)), len(C.graphs), time.time() - t0)
    pd.DataFrame(rows, columns=[*PKEY, "w_e"]).to_parquet(C.edge_path, index=False)


def edge_to_player(w: np.ndarray, src: np.ndarray, dst: np.ndarray, n: int, how: str) -> np.ndarray:
    lists = [[] for _ in range(n)]
    for e, (s, d) in enumerate(zip(src, dst)):
        lists[s].append(w[e])
        if s != d:
            lists[d].append(w[e])
    f = {"sum": np.sum, "max": np.max, "mean": np.mean}[how]
    return np.array([float(f(x)) if x else 0.0 for x in lists])


def stage_tune(C, n_graphs=256):
    """Dò siêu tham số của GNNExplainer mặt nạ đỉnh trên val EURO (không nhìn World Cup), tiêu chí = insertion AUC − deletion AUC
    theo lớp dự đoán, cách bỏ "mean": đúng độ đo dùng để so sánh, để phương pháp đối chứng ở cấu hình tốt nhất của nó."""
    gs = [g for g in load_graphs(C.proc_s) if g.split == "val" and g.x.size(0) >= 3]
    rng = np.random.default_rng(C.seed)
    gs = [gs[i] for i in sorted(rng.choice(len(gs), min(n_graphs, len(gs)), replace=False))]
    nrm = [apply_norm(g, C.norm) for g in gs]
    vs = []
    for g in gs:
        v = coalition_values(C.model, C.norm, g, mode="mean")
        vs.append(v if v[-1] >= 0.5 else 1 - v)
    rows = []
    for ep, lr, ns in itertools.product((10, 25, 50, 100), (0.05, 0.1, 0.2), (1.0, 3.0, 10.0)):
        t0 = time.time()
        m = node_mask_batch(C.model, nrm, epochs=ep, lr=lr, node_size=ns, seed=C.seed)
        c = [removal_curves(v, np.argsort(-a, kind="stable")) for v, a in zip(vs, m)]
        d, i = np.mean([auc(x["deletion"]) for x in c]), np.mean([auc(x["insertion"]) for x in c])
        rows.append({"epochs": ep, "lr": lr, "node_size": ns, "deletion_auc": d, "insertion_auc": i, "criterion": i - d, "seconds": time.time() - t0})
        log.info("%s", {k: round(float(x), 4) for k, x in rows[-1].items()})
    t = pd.DataFrame(rows).sort_values("criterion", ascending=False)
    t.to_csv(C.dir / "tune_node_mask.csv", index=False)
    log.info("chọn: %s (n = %d pha bóng val Euro)", t.iloc[0].to_dict(), len(gs))


def node_params(C) -> dict:
    t = pd.read_csv(C.dir / "tune_node_mask.csv").iloc[0]
    return {"epochs": int(t.epochs), "lr": float(t.lr), "node_size": float(t.node_size)}


def stage_scores(C):
    """Điểm cầu thủ của từng phương pháp, mọi pha bóng → player_scores.parquet."""
    T = Tables(C.vmean)
    edge = pd.read_parquet(C.edge_path)
    grp = {k: g["w_e"].to_numpy() for k, g in edge.groupby(PKEY, sort=False)}
    info = json.load(open(C.out_s / "explanations" / "run_info_gat.json", encoding="utf-8"))
    times = {}

    t0 = time.time()
    NP = node_params(C)
    log.info("GNNExplainer có mặt nạ đỉnh, %s", NP)
    gn = C.norm_graphs
    nm = node_mask_batch(C.model, gn, **NP, seed=C.seed,
                         log=lambda k: log.info("  %d/%d, %.0f s", k, len(gn), time.time() - t0))
    times["gnnexplainer_n"] = time.time() - t0

    t0 = time.time()
    ig, ig_gap = [], []
    for i, g in enumerate(gn):
        a, gap = integrated_gradients(C.model, g, steps=64)
        ig.append(a); ig_gap.append(gap)
        if (i + 1) % 2000 == 0:
            log.info("IG %d/%d, %.0f s", i + 1, len(gn), time.time() - t0)
    times["ig"] = time.time() - t0
    times["shapley_coalitions_mean"] = (json.load(open(C.out / "full_test" / "shapley_info.json", encoding="utf-8"))["seconds"] if C.model_seed == 42
                                        else json.load(open(C.dir / "checks_values.json"))["seconds"]["mean"])

    rows = []
    for i, g in enumerate(C.graphs):
        k = key_of(g)
        v, n = T[k], g.x.size(0)
        full = (1 << n) - 1
        src, dst = g.edge_index.numpy()
        w = grp[k]
        assert len(w) == len(src)
        s = {"shapley": shapley_from_values(v), "solo": np.array([v[1 << j] - v[0] for j in range(n)]),
             "loo": np.array([v[full] - v[full & ~(1 << j)] for j in range(n)]),
             "gnnexplainer": edge_to_player(w, src, dst, n, "sum"), "gnnexplainer_max": edge_to_player(w, src, dst, n, "max"),
             "gnnexplainer_mean": edge_to_player(w, src, dst, n, "mean"), "gnnexplainer_n": nm[i], "ig": ig[i]}
        for j, p in enumerate(g.player_ids.tolist()):
            rows.append((k[0], k[1], int(p), j, *(float(s[m][j]) for m in METHODS)))
    df = pd.DataFrame(rows, columns=["match_id", "possession", "player_id", "node", *METHODS])
    df.to_parquet(C.dir / "player_scores.parquet", index=False)

    # đối chiếu: shapley = φ đã lưu ở bước 11; IG cộng đủ tới đâu
    suffix = "" if C.model_seed == 42 else f"_seed{C.model_seed}"
    old = pd.read_parquet(C.out / "shapley" / f"player_shapley_mean{suffix}.parquet")
    m = df.merge(old[[*PKEY, "player_id", "phi"]], on=[*PKEY, "player_id"])
    y0 = np.array([T[key_of(g)][-1] - T[key_of(g)][0] for g in C.graphs])
    json.dump({"seconds": times, "shapley_max_diff_vs_step11": float((m.shapley - m.phi).abs().max()), "n_rows": len(df),
               "n_rows_matched": len(m), "ig_completeness_gap_mean_abs": float(np.mean(np.abs(ig_gap))),
               "ig_completeness_gap_max_abs": float(np.max(np.abs(ig_gap))),
               "ig_sum_ratio": float(sum(a.sum() for a in ig) / y0.sum()), "ig_steps": 64, "explainer_params": info, "node_mask_params": NP},
              open(C.dir / "scores_info.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    log.info("Đã lưu %d dòng; thời gian %s", len(df), {k: round(v, 1) for k, v in times.items()})


# --------------------------------------------------------------------------- #
def stage_metrics(C):
    """A + B + C: mọi độ đo mức cầu thủ, theo từng pha bóng, với hai cách bỏ cầu thủ."""
    sc = pd.read_parquet(C.dir / "player_scores.parquet")
    by = {k: g.sort_values("node")[METHODS].to_numpy() for k, g in sc.groupby(PKEY, sort=False)}
    tabs = {"mean": Tables(C.vmean), "remove": Tables(C.dir / "v_tables_remove.npz")}
    rows, t0 = [], time.time()
    for i, g in enumerate(C.graphs):
        n = g.x.size(0)
        if n < 3:                                     # 2 cầu thủ: thứ tự gần như không phân biệt được gì
            continue
        k = key_of(g)
        S = by[k]
        y_hat = float(tabs["mean"][k][-1])
        for mode, target in itertools.product(MODES, TARGETS):
            v = tabs[mode][k]
            flip = target == "pred" and y_hat < 0.5
            v = 1 - v if flip else v
            base = {"match_id": k[0], "possession": k[1], "y": float(g.y.view(-1)[0]), "n_players": n, "mode": mode, "target": target,
                    "y_hat": y_hat, "v_empty": float(v[0])}
            b = curve_bounds(v)
            for nm in ("random", "best"):
                rows.append({**base, "method": nm, **b[nm]})
            for mi, m in enumerate(METHODS):
                a = -S[:, mi] if flip and m in SIGNED else S[:, mi]
                d = removal_curves(v, np.argsort(-a, kind="stable"))
                r = {"deletion_auc": auc(d["deletion"]), "insertion_auc": auc(d["insertion"]), "aopc": aopc(d["deletion"])}
                for kk in (1, 2):
                    if n >= kk + 2:
                        r[f"drop{kk}"] = float(v[-1] - d["deletion"][kk])
                r.update(fidelity_players(v, topk_players(a, 0.3), topk_players(np.abs(a), 0.3)))
                rows.append({**base, "method": m, **r})
        if (i + 1) % 2000 == 0:
            log.info("%d/%d, %.0f s", i + 1, len(C.graphs), time.time() - t0)
    df = pd.DataFrame(rows)
    df.to_parquet(C.dir / "metrics_per_graph.parquet", index=False)
    log.info("%d dòng, %.0f s", len(df), time.time() - t0)


def stage_edges(C):
    """D: xoá / giữ 30% cạnh quan trọng nhất, độ đo gốc của GNNExplainer (cạnh), mọi pha bóng."""
    sc = pd.read_parquet(C.dir / "player_scores.parquet")
    by = {k: g.sort_values("node").set_index("node") for k, g in sc.groupby(PKEY, sort=False)}
    edge = pd.read_parquet(C.edge_path)
    grp = {k: g["w_e"].to_numpy() for k, g in edge.groupby(PKEY, sort=False)}
    rows, t0 = [], time.time()
    for i, (g, gr) in enumerate(zip(C.norm_graphs, C.graphs)):
        E = g.edge_index.size(1)
        if E < 3:
            continue
        k = key_of(gr)
        src, dst = g.edge_index.numpy()
        s = by[k]
        base = {"match_id": k[0], "possession": k[1], "y": float(gr.y.view(-1)[0]), "n_edges": E}
        W = {"gnnexplainer": grp[k]}
        for m in ("shapley", "ig", "solo"):
            a = s[m].to_numpy()
            W[m] = (a[src] + a[dst]) / 2
        for m, w in W.items():
            r = fidelity(C.model, g, torch.tensor(w, dtype=torch.float32), C.topk)
            rows.append({**base, "method": m, "fidelity_plus": r["fidelity_plus"], "fidelity_minus": r["fidelity_minus"]})
        r = random_fidelity(C.model, g, C.topk, samples=3, seed=i)
        rows.append({**base, "method": "random", "fidelity_plus": r["fidelity_plus_random"], "fidelity_minus": r["fidelity_minus_random"]})
        if (i + 1) % 2000 == 0:
            log.info("%d/%d, %.0f s", i + 1, len(C.graphs), time.time() - t0)
    pd.DataFrame(rows).to_parquet(C.dir / "edges_per_graph.parquet", index=False)


def stage_stability(C, n_graphs=600, noise=0.05, repeats=2):
    """E: độ lặp lại khi khởi tạo lại và độ ổn định khi nhiễu đặc trưng đỉnh (cùng nhiễu cho mọi phương pháp)."""
    rng = np.random.default_rng(C.seed)
    ok = [i for i, g in enumerate(C.graphs) if g.x.size(0) >= 4]
    idx = sorted(rng.choice(ok, n_graphs, replace=False).tolist())
    info = json.load(open(C.out_s / "explanations" / "run_info_gat.json", encoding="utf-8"))
    P = dict(epochs=info["epochs"], lr=info["lr"], edge_size=info["edge_size"])
    raw = [C.graphs[i] for i in idx]
    nrm = [C.norm_graphs[i] for i in idx]
    x_std = C.norm["x_std"]

    def explain(graphs_raw, graphs_norm, seed):
        ex = build_explainer(C.model, **P)
        with torch.enable_grad():
            masks, _ = explain_batch(ex, graphs_norm, 64, seed=seed)
        out = {"gnnexplainer": [edge_to_player(m.numpy() / max(float(m.sum()), 1e-12), *g.edge_index.numpy(), g.x.size(0), "sum")
                                for m, g in zip(masks, graphs_norm)],
               "gnnexplainer_n": node_mask_batch(C.model, graphs_norm, seed=seed, **node_params(C)),
               "ig": [integrated_gradients(C.model, g, steps=64)[0] for g in graphs_norm],
               "shapley": [shapley_from_values(coalition_values(C.model, C.norm, g, mode="mean")) for g in graphs_raw]}
        return out

    t0 = time.time()
    base = explain(raw, nrm, 1000)
    rows = []

    def compare(other, kind, rep):
        for m in base:
            for i, a, b in zip(idx, base[m], other[m]):
                rho = spearmanr(a, b).correlation if np.std(a) > 0 and np.std(b) > 0 else np.nan
                rows.append({"kind": kind, "rep": rep, "graph": i, "match_id": int(C.graphs[i].match_id), "method": m, "spearman": rho,
                             "top1_same": float(np.argmax(a) == np.argmax(b))})

    for rep in range(repeats):
        compare(explain(raw, nrm, 2000 + 100 * rep), "restart", rep)
        gen = torch.Generator().manual_seed(C.seed + rep)
        nz = [noise * torch.randn(g.x.shape, generator=gen) for g in nrm]
        nrm2, raw2 = [], []
        for g, gr, e in zip(nrm, raw, nz):
            a, b = g.clone(), gr.clone()
            a.x = g.x + e
            b.x = gr.x + e * x_std                     # cùng một nhiễu, trên thang chưa chuẩn hoá
            nrm2.append(a); raw2.append(b)
        compare(explain(raw2, nrm2, 1000), "noise", rep)   # cùng seed khởi tạo: chỉ nhiễu đầu vào thay đổi
        log.info("lần %d xong, %.0f s", rep + 1, time.time() - t0)
    pd.DataFrame(rows).to_parquet(C.dir / "stability_per_graph.parquet", index=False)
    json.dump({"n_graphs": n_graphs, "noise": noise, "repeats": repeats, "min_players": 4, "seconds": time.time() - t0},
              open(C.dir / "stability_info.json", "w"))


# --------------------------------------------------------------------------- #
def boot_means(df: pd.DataFrame, col: str, methods: list[str], n_boot: int, seed: int, ref="shapley") -> pd.DataFrame:
    """Trung bình theo phương pháp, CI 95% bootstrap theo trận; hiệu ghép cặp (ref − phương pháp)."""
    w = df.pivot_table(index=["match_id", "unit"], columns="method", values=col)[methods].dropna()
    g = w.groupby(level=0)
    S, N = g.sum().to_numpy(), g.size().to_numpy()
    rng = np.random.default_rng(seed)
    ix = rng.integers(0, len(N), (n_boot, len(N)))
    B = S[ix].sum(1) / N[ix].sum(1)[:, None]
    pt = S.sum(0) / N.sum()
    r = methods.index(ref)
    rows = []
    for j, m in enumerate(methods):
        d = B[:, r] - B[:, j]
        row = {"metric": col, "method": m, "n": int(N.sum()), "mean": pt[j], "ci_low": np.percentile(B[:, j], 2.5),
               "ci_high": np.percentile(B[:, j], 97.5)}
        if m != ref:
            x = w[ref] - w[m]
            row.update(diff_ref_minus=pt[r] - pt[j], diff_ci_low=np.percentile(d, 2.5), diff_ci_high=np.percentile(d, 97.5),
                       share_ref_greater=float((x > 1e-9).mean()), share_tie=float((x.abs() <= 1e-9).mean()),
                       share_ref_less=float((x < -1e-9).mean()))
        rows.append(row)
    return pd.DataFrame(rows)


def stage_report(C, n_boot=2000):
    df = pd.read_parquet(C.dir / "metrics_per_graph.parquet")
    df["unit"] = df.possession
    out = []
    subsets = {"mọi pha bóng": df, "pha bóng thực sự có sút": df[df.y == 1], "pha bóng có ŷ ≥ 0,5 (theo mô hình)":
               df[df.y_hat >= 0.5], "pha bóng có ŷ < 0,5 (theo mô hình)": df[df.y_hat < 0.5]}
    for sname, d0 in subsets.items():
        for mode, target in itertools.product(MODES, TARGETS):
            d = d0[(d0["mode"] == mode) & (d0.target == target)]
            for col in ("deletion_auc", "insertion_auc", "aopc", "drop1", "drop2"):
                ms = METHODS + ["random", "best"]
                out.append(boot_means(d, col, ms, n_boot, C.seed).assign(subset=sname, mode=mode, target=target))
            for col in ("fid_plus", "fid_minus", "fid_plus_abs", "fid_minus_abs"):
                out.append(boot_means(d[~d.method.isin(["random", "best"])], col, METHODS, n_boot, C.seed).assign(subset=sname, mode=mode, target=target))
    res = pd.concat(out, ignore_index=True)
    res.to_csv(C.dir / "benchmark.csv", index=False)

    if C.model_seed != 42:
        json.dump({"model_seed": C.model_seed, "n_boot": n_boot, "n_graphs_ge3": int(df.groupby(PKEY).ngroups)}, open(C.dir / "report_info.json", "w"), indent=2)
        d = res[(res.subset == "mọi pha bóng") & (res.target == "pred") & res.metric.isin(["deletion_auc", "insertion_auc"])]
        print(f"\n=== GAT seed {C.model_seed} ===")
        print(d[["mode", "metric", "method", "n", "mean", "diff_ref_minus", "diff_ci_low", "diff_ci_high"]].to_string(index=False, float_format=lambda x: f"{x:.4f}"))
        return
    # đối chiếu với bước 18: drop1/drop2 của "mean" trên cùng tập phải khớp
    old = pd.read_csv(C.out / "full_test" / "deletion_all.csv")
    old = old[old.subset == "mọi pha bóng của 64 trận"].set_index(["k", "method"]).mean_drop
    new = res[(res.subset == "mọi pha bóng") & (res["mode"] == "mean") & (res.target == "shot")].set_index(["metric", "method"])["mean"]
    chk = {f"drop{k}_{m}": float(new[(f"drop{k}", m)] - old[(k, {"best": "oracle"}.get(m, m))]) for k in (1, 2)
           for m in ("shapley", "gnnexplainer", "random", "best", "solo")}
    log.info("lệch lớn nhất so với bước 18: %.2e", max(abs(v) for v in chk.values()))

    e = pd.read_parquet(C.dir / "edges_per_graph.parquet")
    e["unit"] = e.possession
    er = pd.concat([boot_means(d, c, ["shapley", "gnnexplainer", "ig", "solo", "random"], n_boot, C.seed).assign(subset=s)
                    for s, d in (("mọi pha bóng", e), ("pha bóng thực sự có sút", e[e.y == 1])) 
                    for c in ("fidelity_plus", "fidelity_minus")], ignore_index=True)
    er.to_csv(C.dir / "benchmark_edges.csv", index=False)

    s = pd.read_parquet(C.dir / "stability_per_graph.parquet")
    st = []
    for kind, d in s.groupby("kind"):
        m = d.groupby(["match_id", "graph", "method"])[["spearman", "top1_same"]].mean().reset_index()
        m["unit"] = m.graph
        for c in ("spearman", "top1_same"):
            st.append(boot_means(m, c, ["shapley", "gnnexplainer", "gnnexplainer_n", "ig"], n_boot, C.seed).assign(kind=kind))
    st = pd.concat(st, ignore_index=True)
    st.to_csv(C.dir / "benchmark_stability.csv", index=False)
    json.dump({"max_diff_vs_step18": max(abs(v) for v in chk.values()), "checks": chk, "n_boot": n_boot, "topk_edges": C.topk,
               "n_graphs_total": len(C.graphs), "n_graphs_ge3": int(df.groupby(PKEY).ngroups)},
              open(C.dir / "report_info.json", "w"), indent=2)
    assert max(abs(v) for v in chk.values()) < 1e-9

    f = lambda x: f"{x:.4f}"
    for mode, target in itertools.product(MODES, TARGETS):
        d = res[(res.subset == "mọi pha bóng") & (res["mode"] == mode) & (res.target == target)]
        print(f"\n=== cách bỏ cầu thủ: {mode}; đích: {target} ===")
        print(d.pivot(index="method", columns="metric", values="mean").reindex(METHODS + ["random", "best"])
              [["deletion_auc", "insertion_auc", "aopc", "drop1", "drop2", "fid_plus", "fid_minus", "fid_plus_abs", "fid_minus_abs"]].to_string(float_format=f))
        print(d[d.method.isin(["gnnexplainer", "gnnexplainer_n", "ig", "solo", "loo"]) & d.metric.isin(["deletion_auc", "insertion_auc", "aopc", "drop1"])]
              [["metric", "method", "n", "diff_ref_minus", "diff_ci_low", "diff_ci_high", "share_ref_greater", "share_tie", "share_ref_less"]].to_string(index=False, float_format=f))
    print("\n=== cạnh ==="); print(er[["subset", "metric", "method", "n", "mean", "diff_ref_minus", "diff_ci_low", "diff_ci_high"]].to_string(index=False, float_format=f))
    print("\n=== ổn định ==="); print(st[["kind", "metric", "method", "n", "mean", "ci_low", "ci_high", "diff_ref_minus", "diff_ci_low", "diff_ci_high"]].to_string(index=False, float_format=f))


class Ctx:
    def __init__(self, cfg_t, cfg_s, model_seed=42):
        self.out, self.out_s, self.model_seed = resolve(cfg_t, "outputs_dir"), resolve(cfg_s, "outputs_dir"), model_seed
        self.dir = self.out / ("explainer_benchmark" if model_seed == 42 else f"explainer_benchmark_seed{model_seed}")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.vmean = self.out / "full_test" / "v_tables_mean.npz" if model_seed == 42 else self.dir / "v_tables_mean.npz"
        self.edge_path = self.out / "explanations" / "edge_importance_gat.parquet" if model_seed == 42 else self.dir / "edge_importance.parquet"
        self.seed, self.topk = cfg_t["seed"], float(cfg_s["explain"]["fidelity_topk"])
        self.proc_s = resolve(cfg_s, "data.processed_dir")
        self.model, self.norm, _ = load_model(self.out_s / "models" / f"gat_seed{model_seed}.pt")
        self.graphs = load_graphs(resolve(cfg_t, "data.processed_dir"))
        self.norm_graphs = [apply_norm(g, self.norm) for g in self.graphs]
        sel = json.loads((self.out_s / "shapley" / "selection.json").read_text(encoding="utf-8"))["selected"]
        assert sel.startswith("shap_mean"), sel


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default="config_wc2022.yaml")
    ap.add_argument("--source-config", default="config.yaml")
    ap.add_argument("--model-seed", type=int, default=42, choices=[42, 43, 44])
    ap.add_argument("--stage", required=True, choices=["values", "edgemask", "tune", "scores", "metrics", "edges", "stability", "report"])
    args = ap.parse_args()
    cfg_t, cfg_s = load_config(args.config), load_config(args.source_config)
    set_seed(cfg_t["seed"])
    C = Ctx(cfg_t, cfg_s, args.model_seed)
    {"values": stage_values, "edgemask": stage_edgemask, "tune": stage_tune, "scores": stage_scores, "metrics": stage_metrics, "edges": stage_edges,
     "stability": stage_stability, "report": stage_report}[args.stage](C)
