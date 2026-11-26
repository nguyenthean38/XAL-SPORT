"""Hình và số liệu bổ sung cho bộ slide thuyết trình chi tiết (phần dữ liệu, mô hình, giải thích).

Chạy SAU scripts/slides/make_figures.py. Mọi con số đọc từ outputs/, data/processed* và web/data.
Dùng: python -X utf8 scripts/slides/make_figures_more.py
Đầu ra: outputs/slides_talk/g*.png và outputs/slides_talk/facts_more.json
"""
import base64
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Rectangle

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src"))
from make_figures import DARK, E, FT, GOLD, GREEN, GREY, INK, LIGHT, OUT, PITCH, RED, ROOT, W, hbars, js, pitch, save, sgn, vn  # noqa: E402

from xai_football.explain.shapley import interaction_from_values  # noqa: E402
from xai_football.graphs.possession_graph import EDGE_FEATURES, GRAPH_FEATURES, NODE_FEATURES  # noqa: E402

F: dict = {}
MUTED = "#4A5651"

if __name__ == "__main__":
    core = js(ROOT / "web" / "data" / "core.js", "WC_CORE")
    names = {int(k): v[0] for k, v in core["players"].items()}
    final = next(m for m in core["matches"] if m["stage"] == "Final")
    md = js(ROOT / "web" / "data" / "m" / f"{final['id']}.js", "WC_MATCH")
    ex = max((p for p in md["poss"] if p["g"] and len(p["pl"]) >= 4), key=lambda p: p["yh"])
    v = np.frombuffer(base64.b64decode(ex["v"]), dtype="<f8")
    n = len(ex["pl"])
    short = ["Di María" if names[p] == "Ángel Di María" else names[p].split()[-1] for p in ex["pl"]]

    # ---- g01. dòng thời gian của pha bóng ví dụ: phần mô hình thấy và cú sút bị cắt ----
    TYPE = {0: ("chuyền", GREEN, "o"), 1: ("dẫn bóng", GREY, "s"), 2: ("rê bóng", GOLD, "D"), 3: ("chạm bóng khác", DARK, "^")}
    evs = [e for e in ex["ev"] if e[1] >= 0]
    lanes = list(dict.fromkeys(e[1] for e in evs))                      # thứ tự xuất hiện
    if ex["pl"].index(ex["sh"]["p"]) not in lanes:
        lanes.append(ex["pl"].index(ex["sh"]["p"]))
    lane = {p: i for i, p in enumerate(lanes)}
    fig, ax = plt.subplots(figsize=(12.4, 4.3))
    xs, ys = list(range(len(evs))), [lane[e[1]] for e in evs]
    ax.plot(xs, ys, color="#B9C4BE", lw=2, zorder=1)
    seen = set()
    for x, e in zip(xs, evs):
        lab, col, mk = TYPE[e[0]]
        ax.scatter(x, lane[e[1]], s=190, color=col, marker=mk, zorder=3, edgecolor="white", linewidth=1.5, label=None if lab in seen else lab)
        seen.add(lab)
    cut = len(evs) - 0.5
    ax.axvline(cut, color=RED, lw=2.2, ls=(0, (5, 3)))
    ax.text(cut - 0.15, -0.72, "điểm cắt", color=RED, fontsize=14, fontweight="bold", ha="right", va="center")
    ax.add_patch(Rectangle((cut, -1), 2.2, len(lanes) + 1, fc="#F4E3DF", ec="none", zorder=0))
    sx = len(evs) + 0.45
    ax.plot([xs[-1], sx], [ys[-1], lane[ex["pl"].index(ex["sh"]["p"])]], color="#B9C4BE", lw=2, ls=(0, (2, 2)), zorder=1)
    ax.scatter(sx, lane[ex["pl"].index(ex["sh"]["p"])], s=520, color=GOLD, marker="*", zorder=3, edgecolor="white", linewidth=1.5, label="cú sút")
    ax.text(cut + 1.1, len(lanes) - 0.35, "mô hình\nKHÔNG thấy", color=RED, fontsize=13.5, fontweight="bold", ha="center", va="center")
    ax.set_yticks(range(len(lanes)), [short[p] for p in lanes], fontsize=15)
    ax.set_ylim(len(lanes) - 0.1, -1.0); ax.set_xlim(-0.6, cut + 2.2)
    ax.set_xticks(range(0, len(evs), 2), [str(k + 1) for k in range(0, len(evs), 2)], fontsize=12)
    ax.set_xlabel("Thứ tự hành động trong pha bóng"); ax.tick_params(axis="y", length=0); ax.spines["left"].set_visible(False)
    ax.grid(axis="y", color="#E6ECE8", lw=1)
    ax.legend(frameon=False, fontsize=13, ncol=5, loc="upper left", bbox_to_anchor=(0.0, 1.14), handletextpad=0.2, columnspacing=1.2)
    save(fig, "g01_timeline.png")
    F["timeline"] = {"n_events_seen": len(evs), "n_passes": sum(1 for e in evs if e[0] == 0), "shooter": names[ex["sh"]["p"]], "xg": ex["xg"]}

    # ---- g02. đường huấn luyện của ba lần huấn luyện GAT ----
    ck = core["provenance"]["checkpoints"]
    fig, ax = plt.subplots(figsize=(7.4, 4.6))
    for seed, col in ((42, GREEN), (43, GOLD), (44, GREY)):
        h = ck[f"gat_seed{seed}"]["history"]; be = ck[f"gat_seed{seed}"]["best_epoch"]
        ax.plot(h["epoch"], h["val_auc_pr"], color=col, lw=2.4, label=f"seed {seed} (giữ epoch {be})")
        ax.scatter([be], [h["val_auc_pr"][be - 1]], s=90, color=col, zorder=3, edgecolor="white", linewidth=1.5)
    ax.set_xlabel("Vòng huấn luyện (epoch)"); ax.set_ylabel("AUC-PR trên tập val của Euro")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda t, _: f"{t:g}".replace(".", ",")))
    ax.grid(color="#E6ECE8", lw=1); ax.legend(frameon=False, fontsize=13, loc="lower right")
    save(fig, "g02_training.png")
    c42 = ck["gat_seed42"]
    F["train"] = {"cfg": c42["train_cfg"], "pos_weight": c42["pos_weight"], "n_params": c42["n_parameters"], "hparams": c42["hparams"],
                  "best": {s: {"epoch": ck[f"gat_seed{s}"]["best_epoch"], "val_auc_pr": ck[f"gat_seed{s}"]["best_val_auc_pr"], "thr": ck[f"gat_seed{s}"]["threshold_val_source"]} for s in (42, 43, 44)},
                  "gcn_params": ck["gcn_seed42"]["n_parameters"]}

    # ---- g03. đường ROC và precision–recall trên World Cup ----
    cv = core["prediction"]["curves"]
    SER = [("vaep_euro", "VAEP-lite", GOLD), ("gat_42", "GAT", GREEN), ("xt_euro", "xT", "#3F7F86"), ("gcn_42", "GCN", GREY)]
    fig, axs = plt.subplots(1, 2, figsize=(11.4, 4.9))
    for col, nm, c in SER:
        axs[0].plot(cv["roc"][col]["fpr"], cv["roc"][col]["tpr"], color=c, lw=3 if col == "gat_42" else 2.2, label=nm)
        axs[1].plot(cv["pr"][col]["recall"], cv["pr"][col]["precision"], color=c, lw=3 if col == "gat_42" else 2.2, label=nm)
    axs[0].plot([0, 1], [0, 1], color="#B9C4BE", lw=1.3); axs[1].axhline(cv["pos_rate"], color="#B9C4BE", lw=1.3)
    axs[0].set_xlabel("Tỉ lệ báo động giả"); axs[0].set_ylabel("Tỉ lệ bắt đúng"); axs[0].set_title("Đường ROC", fontsize=17, fontweight="bold", loc="left", color=INK)
    axs[1].set_xlabel("Recall"); axs[1].set_ylabel("Precision"); axs[1].set_title("Đường precision–recall", fontsize=17, fontweight="bold", loc="left", color=INK)
    for ax in axs:
        ax.set_xlim(0, 1); ax.set_ylim(0, 1.02); ax.grid(color="#E6ECE8", lw=1)
        ax.set_xticks([0, 0.5, 1], ["0", "0,5", "1"]); ax.set_yticks([0, 0.5, 1], ["0", "0,5", "1"])
    axs[0].legend(frameon=False, fontsize=14, loc="lower right")
    save(fig, "g03_roc_pr.png")

    # ---- g04. ma trận tương tác của pha bóng ví dụ ----
    I = interaction_from_values(v)
    order = list(np.argsort(-np.array([sum(I[i]) for i in range(n)])))
    order = list(range(n))
    M = I[np.ix_(order, order)]
    fig, ax = plt.subplots(figsize=(6.6, 5.4))
    mx = np.abs(M).max()
    ax.imshow(np.where(np.eye(n, dtype=bool), np.nan, M), cmap=matplotlib.colors.LinearSegmentedColormap.from_list("d", [RED, "#FFFFFF", GREEN]), vmin=-mx, vmax=mx)
    for i in range(n):
        for j in range(n):
            if i != j:
                ax.text(j, i, sgn(M[i, j], 2), ha="center", va="center", fontsize=15, fontweight="bold", color="white" if abs(M[i, j]) > 0.55 * mx else INK)
    ax.set_xticks(range(n), [short[i] for i in order], fontsize=13.5, rotation=25, ha="right", rotation_mode="anchor")
    ax.set_yticks(range(n), [short[i] for i in order], fontsize=13.5)
    for s_ in ax.spines.values():
        s_.set_visible(False)
    ax.tick_params(length=0)
    save(fig, "g04_interaction.png")
    sh_i, as_i = ex["pl"].index(ex["sh"]["p"]), ex["pl"].index(ex["sh"]["a"])
    it = pd.read_csv(W / "interaction_summary.csv")
    F["interaction"] = {"shooter_assister": float(I[sh_i, as_i]), "mean_abs": float(it[it.group == "mọi cặp"].mean_abs_interaction.iloc[0]),
                        "mean_abs_phi": float(it[it.group.str.startswith("|φ|")].mean_abs_interaction.iloc[0]),
                        "key_mean": float(it[it.group.str.startswith("cặp (kiến tạo, sút): tương tác")].mean_interaction.iloc[0]),
                        "key_share_neg": float(1 - it[it.group.str.startswith("cặp (kiến tạo, sút): tương tác")].share_positive.iloc[0]),
                        "n_key": int(it[it.group.str.startswith("cặp (kiến tạo, sút): tương tác")].n_pairs.iloc[0])}

    # ---- g05. lưới xT học trên train Euro ----
    g = np.load(ROOT / "outputs" / "xt_grid.npy").reshape(12, 8)
    fig, ax = plt.subplots(figsize=(7.2, 4.9))
    ax.imshow(g.T, extent=[0, 120, 80, 0], cmap=matplotlib.colors.LinearSegmentedColormap.from_list("g", ["#F1F6F2", GREEN, DARK]), aspect="equal")
    for i in range(12):
        for j in range(8):
            if g[i, j] >= 0.02:
                ax.text(i * 10 + 5, j * 10 + 5, vn(g[i, j], 2), ha="center", va="center", fontsize=10.5, color="white" if g[i, j] > 0.12 else INK)
    ax.plot([0, 120, 120, 0, 0], [0, 0, 80, 80, 0], color=INK, lw=1.2); ax.plot([60, 60], [0, 80], color=INK, lw=0.8)
    ax.axis("off"); ax.text(60, 85, "Hướng tấn công  →", ha="center", va="center", fontsize=13, color=MUTED)
    save(fig, "g05_xt.png")

    # ---- g06. số cầu thủ mỗi pha bóng và số nhóm con phải duyệt ----
    npz = np.load(FT / "v_tables_mean.npz")
    cnt = pd.Series(npz["n_players"]).value_counts().sort_index()
    fig, ax = plt.subplots(figsize=(7.6, 4.6))
    ax.bar(cnt.index, cnt.values, color=GREEN, width=0.7)
    for k, c in cnt.items():
        ax.text(k, c + 30, f"{c:,}".replace(",", "."), ha="center", fontsize=12.5, color=INK)
        ax.text(k, -cnt.max() * 0.16, f"{2 ** k:,}".replace(",", "."), ha="center", fontsize=12, color=GOLD, fontweight="bold")
    ax.text(1.2, -cnt.max() * 0.16, "2ⁿ =", ha="right", fontsize=12.5, color=GOLD, fontweight="bold")
    ax.set_xticks(cnt.index); ax.set_xlabel("Số cầu thủ tham gia pha bóng (n)", labelpad=30); ax.set_ylabel("Số pha bóng")
    ax.set_xlim(1.3, 11.7); ax.grid(axis="y", color="#E6ECE8", lw=1)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda t, _: f"{int(t):,}".replace(",", ".")))
    save(fig, "g06_nplayers.png")
    F["nplayers"] = {int(k): int(c) for k, c in cnt.items()}

    # ---- g07. thí nghiệm ban đầu: dò α ----
    al = pd.read_csv(ROOT / "outputs" / "hc_alpha_search.csv")
    fig, ax = plt.subplots(figsize=(7.4, 4.6))
    ax.plot(al.alpha, al.rho_val_mean, color=GREEN, lw=2.8, marker="o", ms=6)
    ax.scatter([al.alpha.iloc[0]], [al.rho_val_mean.iloc[0]], s=260, color=GOLD, zorder=3, edgecolor="white", linewidth=2)
    ax.annotate(f"tốt nhất tại α = 0\nρ = {vn(al.rho_val_mean.iloc[0])}", (0, al.rho_val_mean.iloc[0]), xytext=(0.42, al.rho_val_mean.iloc[0] + 0.005), fontsize=14, fontweight="bold", color=INK, va="top",
                arrowprops=dict(arrowstyle="-", color="#B9C4BE", lw=1.2))
    ax.set_xlabel("α: tỉ trọng của PageRank trong điểm kết hợp"); ax.set_ylabel("Spearman với xG + xA (val Euro)")
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda t, _: f"{t:g}".replace(".", ",")))
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda t, _: f"{t:g}".replace(".", ",")))
    ax.grid(color="#E6ECE8", lw=1)
    save(fig, "g07_alpha.png")
    F["alpha"] = {"rho_alpha0": float(al.rho_val_mean.iloc[0]), "rho_alpha1": float(al.rho_val_mean.iloc[-1]), "n_val": int(al.n_team_matches.iloc[0])}

    # ---- g08. rò rỉ nhãn trước và sau khi cắt đối xứng ----
    lk = pd.read_csv(ROOT / "outputs" / "leak_check.csv")
    fig, ax = plt.subplots(figsize=(7.0, 3.6))
    hbars(ax, ["Chỉ cắt trước cú sút\n(cách cũ)", "Cắt đối xứng\n(cách dùng)"], lk.auc_last_fail.tolist(), [RED, GREEN], lambda x: vn(x, 2), xmax=1.12, size=17, ref=0.5)
    ax.text(0.5, 1.62, "đoán bừa", ha="center", fontsize=12.5, color=INK); ax.set_ylim(-0.6, 1.8)
    ax.set_xlabel("AUC khi chỉ hỏi: hành động cuối có hỏng không?")
    save(fig, "g08_leak.png")
    F["leak"] = {"auc_old": float(lk.auc_last_fail.iloc[0]), "auc_new": float(lk.auc_last_fail.iloc[1]), "frac_fail_y0": float(lk.frac_last_fail_y0.iloc[0]), "frac_fail_y1": float(lk.frac_last_fail_y1.iloc[0])}

    # ---- g09. AUC theo số cầu thủ tham gia ----
    bd = pd.read_csv(FT / "classification_breakdown.csv")
    b = bd[bd.dimension == "Số cầu thủ tham gia"].set_index("group").loc[["2", "3", "4", "5–6", "7–8", "9–11"]]
    fig, ax = plt.subplots(figsize=(7.0, 4.5))
    ax.bar(range(len(b)), b.auc_roc, color=GREEN, width=0.66)
    for k, (a, m) in enumerate(zip(b.auc_roc, b.n)):
        ax.text(k, a + 0.008, vn(a, 2), ha="center", fontsize=15, fontweight="bold", color=INK)
        ax.text(k, 0.615, f"{m:,}".replace(",", "."), ha="center", fontsize=11.5, color="white")
    ax.set_xticks(range(len(b)), b.index, fontsize=14); ax.set_ylim(0.6, 1.02); ax.set_yticks([0.6, 0.7, 0.8, 0.9, 1.0], ["0,6", "0,7", "0,8", "0,9", "1"])
    ax.set_xlabel("Số cầu thủ tham gia pha bóng (số trong cột: số pha bóng)"); ax.set_ylabel("AUC-ROC của GAT"); ax.grid(axis="y", color="#E6ECE8", lw=1)
    save(fig, "g09_auc_by_n.png")
    F["auc_by_n"] = {k: float(a) for k, a in zip(b.index, b.auc_roc)}

    # ---- số liệu bảng ----
    ee = pd.read_parquet(ROOT / "data" / "processed" / "events.parquet", columns=["match_id", "player_id"])
    ep = pd.read_parquet(ROOT / "data" / "processed" / "possessions.parquet")
    gs = pd.read_csv(ROOT / "outputs" / "graph_dataset_stats.csv")
    T = core["provenance"]["target"]
    F["data"] = {"euro": {"matches": int(ee.match_id.nunique()), "events": int(len(ee)), "players": int(ee.player_id.nunique()), "possessions": int(len(ep)), "shot_rate": float(ep.y.mean()),
                          "graphs": int(gs.n_graphs.sum()), "mean_nodes": float((gs.mean_nodes * gs.n_graphs).sum() / gs.n_graphs.sum())},
                 "wc": {"matches": T["n_matches"], "events": T["n_events"], "players": T["n_players"], "possessions": T["n_possessions"], "shot_rate": T["n_possessions_with_shot"] / T["n_possessions"],
                        "graphs": T["n_graphs"], "mean_nodes": T["mean_players_per_graph"]}}
    F["features"] = {"node": NODE_FEATURES, "edge": EDGE_FEATURES, "graph": GRAPH_FEATURES}
    mc = pd.read_csv(ROOT / "outputs" / "model_comparison.csv")
    F["euro_bench"] = json.loads(mc[mc.split == "test"][["model", "n", "auc_roc_mean", "auc_roc_std", "auc_pr_mean", "auc_pr_std", "f1", "precision", "recall"]].to_json(orient="records"))
    vs = pd.read_csv(E / "variant_selection.csv")
    F["variants"] = json.loads(vs[["column", "rho_val_mean", "rho_test_mean", "selected_on_val"]].to_json(orient="records"))
    pf = pd.read_csv(W / "credit_profile.csv")
    F["profile_rows"] = json.loads(pf[["column", "rho_xg_xa", "rho_buildup_nf", "stability", "share_nonfinisher", "zero_share", "sum_ratio", "deletion_drop"]].to_json(orient="records"))
    ab = pd.read_csv(ROOT / "outputs" / "gnn_ablation.csv")
    F["ablation"] = json.loads(ab[["model_variant", "auc_roc_test", "auc_pr_test"]].to_json(orient="records"))
    em = pd.read_csv(FT / "explainer_metrics.csv"); em = em[em.subset.str.startswith("mọi pha bóng")].set_index("metric")
    F["explainer"] = {k: float(em.loc[k, "mean"]) for k in ("fidelity_plus", "fidelity_plus_random", "fidelity_minus", "fidelity_minus_random", "sparsity")}
    hc = pd.read_csv(ROOT / "outputs" / "wc2022" / "generalization_hc.csv")
    F["gnnexp_rho_wc"] = float(hc[hc.method.str.startswith("XAI thuần")].rho_mean.iloc[0])
    F["pagerank_rho_wc"] = float(hc[hc.method.str.startswith("PageRank")].rho_mean.iloc[0])
    (OUT / "facts_more.json").write_text(json.dumps(F, ensure_ascii=False, indent=1), encoding="utf-8")
    print("hình bổ sung:", len(list(OUT.glob("g*.png"))), "· facts_more.json")
    print(json.dumps({k: F[k] for k in ("timeline", "leak", "alpha", "interaction", "data")}, ensure_ascii=False)[:1500])
