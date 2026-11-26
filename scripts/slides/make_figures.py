"""Hình và số liệu cho bộ slide thuyết trình (scripts/slides/build_slides_talk.js).

Mọi con số đọc thẳng từ outputs/ (bước 07 – 18) và web/data (bước 19); không số nào gõ tay.
Dùng: python -X utf8 scripts/slides/make_figures.py
Đầu ra: outputs/slides_talk/*.png và outputs/slides_talk/facts.json
"""
import base64
import json
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
import numpy as np
import pandas as pd
from matplotlib.patches import Arc, FancyArrowPatch, Rectangle

ROOT = Path(__file__).resolve().parents[2]
OUT, E, W, FT = ROOT / "outputs" / "slides_talk", ROOT / "outputs" / "shapley", ROOT / "outputs" / "wc2022" / "shapley", ROOT / "outputs" / "wc2022" / "full_test"
OUT.mkdir(parents=True, exist_ok=True)

GREEN, DARK, GOLD, GREY, LIGHT, RED, INK, PITCH = "#1E8A5A", "#0F3D2E", "#D4951B", "#9AA5A0", "#D3DFD7", "#C8402F", "#1C2420", "#1F6B4C"
plt.rcParams.update({"font.family": "Segoe UI", "font.size": 15, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#B9C4BE",
                     "axes.labelcolor": "#4A5651", "xtick.color": "#4A5651", "ytick.color": INK, "axes.axisbelow": True, "savefig.dpi": 200,
                     "savefig.facecolor": "white", "figure.facecolor": "white"})
vn = lambda v, d=3: f"{v:.{d}f}".replace(".", ",")
pct = lambda v, d=0: f"{100 * v:.{d}f}".replace(".", ",") + "%"
sgn = lambda v, d=3: ("+" if v >= 0 else "−") + vn(abs(v), d)
FACTS: dict = {}


def save(fig, name):
    fig.savefig(OUT / name, bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)


def js(path: Path, call: str):
    return json.loads(re.match(rf"{call}\((.*)\);\s*$", path.read_text(encoding="utf-8"), re.S).group(1))


def hbars(ax, labels, values, colors, fmt, xmax=None, lo=None, hi=None, size=17, ref=None):
    y = np.arange(len(labels))[::-1]
    ax.barh(y, values, color=colors, height=0.62)
    if lo is not None:
        ax.errorbar(values, y, xerr=[np.array(values) - np.array(lo), np.array(hi) - np.array(values)], fmt="none", ecolor=INK, elinewidth=1.6, capsize=5)
    xmax = xmax or max(hi if hi is not None else values) * 1.18
    for yi, v, h_ in zip(y, values, hi if hi is not None else values):
        ax.text(max(h_, 0) + 0.012 * xmax, yi, fmt(v), va="center", ha="left", fontsize=size, fontweight="bold", color=INK)
    ax.set_yticks(y, labels, fontsize=size - 1)
    ax.set_xlim(min(0, min(values) * 1.15), xmax)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", color="#E6ECE8", lw=1)
    ax.spines["left"].set_visible(False)
    if ref is not None:
        ax.axvline(ref, color=INK, lw=1.2, ls=(0, (4, 3)))
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda t, _: f"{t:g}".replace(".", ",")))


# --------------------------------------------------------------------------- #
# sân bóng
# --------------------------------------------------------------------------- #
def pitch(ax):
    ax.add_patch(Rectangle((0, 0), 120, 80, fc=PITCH, ec="none"))
    for i in range(6):
        if i % 2:
            ax.add_patch(Rectangle((i * 20, 0), 20, 80, fc="#1B6146", ec="none"))
    lw, c = 1.6, (1, 1, 1, 0.7)
    ax.plot([0, 120, 120, 0, 0], [0, 0, 80, 80, 0], color=c, lw=lw)
    ax.plot([60, 60], [0, 80], color=c, lw=lw)
    ax.add_patch(plt.Circle((60, 40), 10, fill=False, color=c, lw=lw))
    for x0, s in ((0, 1), (120, -1)):
        ax.plot([x0, x0 + s * 18, x0 + s * 18, x0], [18, 18, 62, 62], color=c, lw=lw)
        ax.plot([x0, x0 + s * 6, x0 + s * 6, x0], [30, 30, 50, 50], color=c, lw=lw)
        ax.plot([x0, x0 - s * 2.2, x0 - s * 2.2, x0], [36, 36, 44, 44], color=c, lw=lw)
    ax.add_patch(Arc((18, 40), 20, 20, theta1=-53, theta2=53, color=c, lw=lw))
    ax.add_patch(Arc((102, 40), 20, 20, theta1=127, theta2=233, color=c, lw=lw))
    ax.set_xlim(-3, 123); ax.set_ylim(83, -3); ax.set_aspect("equal"); ax.axis("off")


def draw_possession(ax, p, names, jersey, size, fill, edges=True, shot=True, label_extra=None, zoom=True, fs=14):
    """size / fill: hàm (i) → bán kính, màu của cầu thủ thứ i. zoom: chỉ vẽ phần sân có pha bóng (giữ tỉ lệ)."""
    pitch(ax)
    X, Y = np.array(p["px"]) * 120, np.array(p["py"]) * 80
    if zoom:
        x0, x1 = max(-3.0, X.min() - 18), 120.6
        h = (x1 - x0) * 0.6
        yc = float(np.clip(max((Y.min() + Y.max()) / 2 + 3, Y.max() + 15 - h / 2), h / 2 - 3, 89.5 - h / 2))
        ax.add_patch(Rectangle((max(x0, 0), 80), 120 - max(x0, 0), 9.5, fc="#1B6146", ec="none", zorder=0))
        ax.set_xlim(x0, x1); ax.set_ylim(yc + h / 2, yc - h / 2)
    if edges:
        mx = max(e[2] for e in p["e"])
        both = {(e[0], e[1]) for e in p["e"]}
        for a, b, cnt, *_ in p["e"]:
            if a == b:
                continue
            rad = 0.22 if (b, a) in both else 0.1
            ax.add_patch(FancyArrowPatch((X[a], Y[a]), (X[b], Y[b]), connectionstyle=f"arc3,rad={rad}", arrowstyle="-|>", mutation_scale=22,
                                         lw=2 + 3 * cnt / mx, color="white", alpha=0.92, shrinkA=14, shrinkB=16, zorder=2))
    if shot and p["sh"]:
        sh = p["sh"]
        ax.add_patch(FancyArrowPatch((sh["x"] * 120, sh["y"] * 80), (sh["ex"] * 120, sh["ey"] * 80), arrowstyle="-|>", mutation_scale=20, lw=2.6,
                                     color="#FFD166", ls=(0, (3, 2)), zorder=2))
    for i, pid in enumerate(p["pl"]):
        ax.add_patch(plt.Circle((X[i], Y[i]), size(i), fc=fill(i), ec="white", lw=2.2, zorder=3))
        ax.text(X[i], Y[i] + 0.2, str(jersey[str(pid)]), ha="center", va="center", color="white", fontsize=13, fontweight="bold", zorder=4)
        t = names[pid].split()[-1] if names[pid] != "Ángel Di María" else "Di María"
        if label_extra and label_extra(i):
            t += "\n" + label_extra(i)
        # nhãn đặt ra xa các cầu thủ đứng gần, để cụm đông người không đè chữ lên nhau
        near = [(X[j], Y[j]) for j in range(len(X)) if j != i and np.hypot(X[j] - X[i], Y[j] - Y[i]) < 24]
        if near:
            cx, cy = np.mean(near, axis=0)
            ang = np.arctan2(Y[i] - cy, X[i] - cx)
        else:
            ang = np.pi / 2
        k = int(np.round(ang / (np.pi / 2))) % 4                    # 0 phải, 1 dưới, 2 trái, 3 trên (trục y hướng xuống)
        r = size(i) + 1.6
        lx, ly, ha, va = [(X[i] + r, Y[i], "left", "center"), (X[i], Y[i] + r, "center", "top"), (X[i] - r, Y[i], "right", "center"), (X[i], Y[i] - r, "center", "bottom")][k]
        ax.text(lx, ly, t, ha=ha, va=va, color="white", fontsize=fs, fontweight="bold", zorder=5, linespacing=1.05)


# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    core = js(ROOT / "web" / "data" / "core.js", "WC_CORE")
    names = {int(k): v[0] for k, v in core["players"].items()}
    final = next(m for m in core["matches"] if m["stage"] == "Final")
    md = js(ROOT / "web" / "data" / "m" / f"{final['id']}.js", "WC_MATCH")
    ex = max((p for p in md["poss"] if p["g"] and len(p["pl"]) >= 4), key=lambda p: p["yh"])       # cùng pha bóng ví dụ của trang web
    v = np.frombuffer(base64.b64decode(ex["v"]), dtype="<f8")
    n = len(ex["pl"])
    shap = pd.read_parquet(W / "player_shapley_mean.parquet")
    sx = shap[(shap.match_id == final["id"]) & (shap.possession == ex["id"])].set_index("player_id")
    phi = np.array([sx.loc[p, "phi"] for p in ex["pl"]])
    assert abs(phi.sum() - (v[-1] - v[0])) < 1e-12 and abs(v[-1] - ex["yh"]) < 1e-12
    pn = [names[p] for p in ex["pl"]]
    short = ["Di María" if x == "Ángel Di María" else x.split()[-1] for x in pn]
    shooter, assister = ex["pl"].index(ex["sh"]["p"]), ex["pl"].index(ex["sh"]["a"])
    FACTS["example"] = {"match": f"{core['teams'][final['home']]} {final['hs']}–{final['as']} {core['teams'][final['away']]}", "team": core["teams"][ex["t"]],
                        "minute": ex["mi"], "second": ex["se"], "yhat": float(v[-1]), "v0": float(v[0]), "n": n, "n_coalitions": int(len(v)),
                        "players": pn, "short": short, "phi": phi.tolist(), "shooter": pn[shooter], "assister": pn[assister], "xg": ex["xg"],
                        "play_pattern": ex["pp"], "sum_phi": float(phi.sum())}
    J = md["jersey"]
    R = lambda i: 3.2 + 4.6 * np.sqrt(abs(phi[i]) / np.abs(phi).max())

    # ---- 1. xG + xA so với Shapley trên cùng pha bóng ----
    fig, axs = plt.subplots(1, 2, figsize=(15, 5.4))
    draw_possession(axs[0], ex, names, J, lambda i: 4.3, lambda i: GOLD if i in (shooter, assister) else "#6F7C76",
                    label_extra=lambda i: "sút" if i == shooter else "chuyền cuối" if i == assister else "")
    axs[0].set_title("xG + xA: chỉ 2 người được ghi công", fontsize=20, fontweight="bold", color=INK, pad=10)
    draw_possession(axs[1], ex, names, J, R, lambda i: GOLD, label_extra=lambda i: sgn(phi[i]))
    axs[1].set_title("Shapley: cả 5 người đều có phần", fontsize=20, fontweight="bold", color=INK, pad=10)
    fig.subplots_adjust(wspace=0.04)
    save(fig, "f01_two_views.png")

    # ---- 2. pha bóng thành đồ thị ----
    fig, ax = plt.subplots(figsize=(10.6, 7.1))
    draw_possession(ax, ex, names, J, lambda i: 4.3, lambda i: DARK)
    save(fig, "f02_graph.png")

    # ---- 3. AUC của bốn mô hình trên World Cup ----
    met = pd.read_csv(FT / "classification_metrics.csv")
    met = met[met.subset.str.startswith("mọi")].set_index("column")
    ci = pd.read_csv(FT / "classification_ci.csv").set_index(["column", "metric"])
    cols, labs = ["vaep_euro", "gat_42", "xt_euro", "gcn_42"], ["VAEP-lite\n(mô hình cây)", "GAT\n(mô hình của đồ án)", "xT", "GCN"]
    fig, axs = plt.subplots(1, 2, figsize=(12.4, 4.5), sharey=True)
    for ax, m, title, xm in ((axs[0], "auc_roc", "AUC-ROC", 1.12), (axs[1], "auc_pr", "AUC-PR", 1.0)):
        hbars(ax, labs, [met.loc[c, m] for c in cols], [GREEN if c == "gat_42" else GREY for c in cols], lambda x: vn(x), xmax=xm,
              lo=[ci.loc[(c, m), "ci_low"] for c in cols], hi=[ci.loc[(c, m), "ci_high"] for c in cols])
        ax.set_title(title, fontsize=19, fontweight="bold", color=INK, loc="left")
        ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0], ["0", "0,25", "0,5", "0,75", "1"])
    axs[1].axvline(core["prediction"]["curves"]["pos_rate"], color=INK, lw=1.2, ls=(0, (4, 3)))
    axs[1].text(core["prediction"]["curves"]["pos_rate"] + 0.012, 3.52, f"đoán bừa: {vn(core['prediction']['curves']['pos_rate'], 2)}", fontsize=13, color="#4A5651", va="center")
    axs[0].axvline(0.5, color=INK, lw=1.2, ls=(0, (4, 3)))
    axs[0].text(0.512, 3.52, "đoán bừa: 0,5", fontsize=13, color="#4A5651", va="center")
    for ax in axs:
        ax.set_ylim(-0.5, 3.75)
    save(fig, "f03_auc.png")
    FACTS["pred"] = {c: {k: float(met.loc[c, k]) for k in ("auc_roc", "auc_pr", "precision", "recall", "f1", "threshold")} |
                     {"roc_lo": float(ci.loc[(c, "auc_roc"), "ci_low"]), "roc_hi": float(ci.loc[(c, "auc_roc"), "ci_high"])} for c in cols}
    g = met.loc["gat_42"]
    FACTS["gat"] = {k: float(g[k]) for k in ("tp", "fp", "tn", "fn", "ece", "mean_pred", "pos_rate", "brier", "n", "n_pos")}

    # ---- 4. chuyển từ Euro sang World Cup ----
    seeds = pd.read_csv(FT / "classification_summary_seeds.csv")
    sw = seeds[(seeds.arch == "GAT") & seeds.subset.str.startswith("mọi")].iloc[0]
    eb = pd.read_csv(ROOT / "outputs" / "model_comparison.csv")
    ge = eb[(eb.model == "GAT") & (eb.split == "test")].iloc[0]
    fig, ax = plt.subplots(figsize=(8.6, 5.2))
    x = np.arange(2); w = 0.36
    b1 = ax.bar(x - w / 2, [ge.auc_roc_mean, ge.auc_pr_mean], w, color=GREY, yerr=[ge.auc_roc_std, ge.auc_pr_std], capsize=5, label="Euro 2024, phần test (7 trận)")
    b2 = ax.bar(x + w / 2, [sw.auc_roc_mean, sw.auc_pr_mean], w, color=GREEN, yerr=[sw.auc_roc_std, sw.auc_pr_std], capsize=5, label="World Cup 2022 (64 trận, chưa từng thấy)")
    for bars in (b1, b2):
        for b in bars:
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.035, vn(b.get_height()), ha="center", fontsize=18, fontweight="bold", color=INK)
    ax.set_xticks(x, ["AUC-ROC", "AUC-PR"], fontsize=17); ax.set_ylim(0, 1.12); ax.set_yticks([0, 0.5, 1], ["0", "0,5", "1"])
    ax.grid(axis="y", color="#E6ECE8", lw=1); ax.legend(frameon=False, fontsize=14, loc="upper right", bbox_to_anchor=(1.0, 1.16))
    save(fig, "f04_transfer.png")
    FACTS["transfer"] = {"euro_roc": float(ge.auc_roc_mean), "euro_pr": float(ge.auc_pr_mean), "wc_roc": float(sw.auc_roc_mean), "wc_roc_std": float(sw.auc_roc_std),
                         "wc_pr": float(sw.auc_pr_mean), "wc_pr_std": float(sw.auc_pr_std)}

    # ---- 5. hai thứ tự thêm cầu thủ: phần của cùng một người khác nhau ----
    order_a = list(np.argsort([-phi[i] for i in range(n)])[::-1])                 # người quan trọng nhất vào SAU CÙNG
    order_b = order_a[::-1]                                                        # … và vào ĐẦU TIÊN
    star = int(np.argmax(phi))
    fig, axs = plt.subplots(1, 2, figsize=(11.6, 5.4), sharey=True)
    marg = {}
    for ax, order, title in ((axs[0], order_a, f"Thứ tự 1: {short[star]} vào sau cùng"), (axs[1], order_b, f"Thứ tự 2: {short[star]} vào đầu tiên")):
        S, cur = 0, v[0]
        ax.bar(0, v[0], color=LIGHT, width=0.7); ax.text(0, v[0] + 0.02, vn(v[0], 2), ha="center", fontsize=14, color="#4A5651")
        for k, i in enumerate(order, start=1):
            S |= 1 << i; nxt = v[S]
            ax.bar(k, nxt - cur, bottom=cur, color=GOLD if i == star else GREY, width=0.7)
            ax.text(k, max(nxt, cur) + 0.02, sgn(nxt - cur, 2), ha="center", fontsize=15, fontweight="bold" if i == star else "normal", color=INK)
            if i == star:
                marg[title] = float(nxt - cur)
            cur = nxt
        ax.axhline(v[-1], color=DARK, lw=1.4, ls=(0, (4, 3)))
        ax.text(-0.46, v[-1] + 0.015, f"ŷ = {vn(v[-1], 2)}", ha="left", va="bottom", fontsize=14, color=DARK, fontweight="bold")
        ax.set_xticks(range(n + 1), ["chưa\ncó ai"] + [short[i].replace("MacAllister", "Mac\nAllister") for i in order], fontsize=13)
        ax.set_title(title, fontsize=18, fontweight="bold", color=INK, loc="left")
        ax.set_ylim(0, 1.08); ax.grid(axis="y", color="#E6ECE8", lw=1); ax.set_xlim(-0.5, n + 0.5)
        ax.set_yticks([0, 0.25, 0.5, 0.75, 1], ["0", "0,25", "0,5", "0,75", "1"])
    axs[0].set_ylabel("Xác suất dẫn đến cú sút theo mô hình")
    save(fig, "f05_orders.png")
    FACTS["orders"] = {"star": pn[star], "last": list(marg.values())[0], "first": list(marg.values())[1], "phi": float(phi[star]), "n_orders": int(np.prod(range(1, n + 1)))}

    # ---- 6. sân + thác nước của pha bóng ví dụ ----
    fig, ax = plt.subplots(figsize=(8.2, 5.5))
    draw_possession(ax, ex, names, J, R, lambda i: GOLD, label_extra=lambda i: sgn(phi[i]))
    save(fig, "f06_pitch_phi.png")
    order = list(np.argsort(-phi))
    fig, ax = plt.subplots(figsize=(7.6, 5.4))
    labels = ["Chưa có ai"] + [short[i] for i in order] + ["Dự đoán ŷ"]
    starts = np.concatenate([[0], v[0] + np.concatenate([[0], np.cumsum(phi[order])[:-1]]), [0]])
    widths = np.concatenate([[v[0]], phi[order], [v[-1]]])
    y = np.arange(len(labels))[::-1]
    ax.barh(y, widths, left=starts, color=[LIGHT] + [GOLD] * n + [DARK], height=0.62)
    for yi, s_, w_, k in zip(y, starts, widths, range(len(labels))):
        ax.text(s_ + w_ + 0.015, yi, vn(w_) if k in (0, len(labels) - 1) else sgn(w_), va="center", fontsize=16, fontweight="bold", color=INK)
    ax.set_yticks(y, labels, fontsize=16); ax.set_xlim(0, 1.12); ax.tick_params(axis="y", length=0); ax.spines["left"].set_visible(False)
    ax.grid(axis="x", color="#E6ECE8", lw=1); ax.set_xticks([0, 0.25, 0.5, 0.75, 1], ["0", "0,25", "0,5", "0,75", "1"])
    save(fig, "f06_waterfall.png")

    # ---- 7. tổng điểm / dự đoán ----
    pf = pd.read_csv(W / "credit_profile.csv").set_index("column")
    pe = pd.read_csv(E / "credit_profile.csv").set_index("column")
    sel = json.loads((E / "selection.json").read_text(encoding="utf-8"))["selected"]
    vsel = json.loads((E / "vaep_shap_selection.json").read_text(encoding="utf-8"))["selected"]
    fig, ax = plt.subplots(figsize=(8.8, 4.6))
    hbars(ax, ["Bỏ-một-người", "Shapley", "Một mình"], [pf.loc["leave_one_out", "sum_ratio"], pf.loc[sel, "sum_ratio"], pf.loc["solo", "sum_ratio"]], [GREY, GREEN, GREY],
          lambda x: pct(x), xmax=1.55, size=19, ref=1.0)
    ax.set_xticks([0, 0.5, 1, 1.5], ["0%", "50%", "100%", "150%"])
    ax.text(1.0, 2.72, "đúng bằng dự đoán", ha="center", fontsize=14, color=INK)
    ax.set_ylim(-0.6, 2.95)
    save(fig, "f07_sum.png")

    # ---- 8. ai được ghi công ----
    fig, axs = plt.subplots(1, 2, figsize=(12.6, 4.0))
    hbars(axs[0], ["Shapley trên GAT", "TreeSHAP trên VAEP-lite"], [pf.loc[sel, "zero_share"], pf.loc[vsel, "zero_share"]], [GREEN, GREY], lambda x: pct(x), xmax=0.8, size=18)
    axs[0].set_title("Cầu thủ tham gia mà nhận đúng 0 điểm", fontsize=17, fontweight="bold", color=INK, loc="left"); axs[0].set_xticks([0, 0.25, 0.5, 0.75], ["0%", "25%", "50%", "75%"])
    hbars(axs[1], ["Shapley trên GAT", "TreeSHAP trên VAEP-lite"], [pf.loc[sel, "share_nonfinisher"], pf.loc[vsel, "share_nonfinisher"]], [GREEN, GREY], lambda x: pct(x, 1), xmax=0.8, size=18,
          ref=float(pf.loc[sel, "nonfinisher_share_of_participants"]))
    axs[1].set_title("Phần công cho người không sút, không chuyền cuối", fontsize=17, fontweight="bold", color=INK, loc="left"); axs[1].set_xticks([0, 0.25, 0.5, 0.75], ["0%", "25%", "50%", "75%"])
    axs[1].text(float(pf.loc[sel, "nonfinisher_share_of_participants"]), 1.55, f"họ chiếm {pct(pf.loc[sel, 'nonfinisher_share_of_participants'])} số người tham gia", ha="center", fontsize=12.5, color=INK)
    axs[1].set_ylim(-0.6, 1.75); axs[1].set_yticklabels([]); axs[0].set_ylim(-0.6, 1.75)
    fig.subplots_adjust(wspace=0.08)
    save(fig, "f08_coverage.png")

    # ---- 9. tương quan với xG + xA ----
    NM = {sel: "Shapley trên GAT", "solo": "Một mình trên GAT", vsel: "TreeSHAP trên VAEP-lite", "xai_norm": "GNNExplainer", "xgchain": "xGChain", "leave_one_out": "Bỏ-một-người trên GAT",
          "xt_contrib": "xT", "vaep_contrib": "VAEP-lite gốc", "c_norm": "PageRank"}
    d = pf.loc[list(NM)].sort_values("rho_xg_xa", ascending=False)
    fig, ax = plt.subplots(figsize=(8.0, 5.2))
    hbars(ax, [NM[c] for c in d.index], d.rho_xg_xa.tolist(), [GREEN if c == sel else GREY for c in d.index], lambda x: vn(x), xmax=0.78, size=16)
    ax.set_xlabel("Spearman với xG + xA, trung bình 127 đội-trận")
    save(fig, "f09_rho.png")

    # ---- 10. độ ổn định ----
    d = pf.loc[[sel, "solo", "c_norm", "xai_norm", vsel, "xt_contrib", "leave_one_out", "vaep_contrib", "xgchain"]].sort_values("stability", ascending=False)
    fig, ax = plt.subplots(figsize=(8.0, 5.2))
    hbars(ax, [NM[c] for c in d.index], d.stability.tolist(), [GREEN if c == sel else GREY for c in d.index], lambda x: vn(x, 2), xmax=1.08, size=16,
          lo=d.stability_ci_low.tolist(), hi=d.stability_ci_high.tolist())
    ax.set_xlabel("Spearman giữa điểm trận lẻ và trận chẵn")
    save(fig, "f10_stability.png")

    # ---- 11. xoá cầu thủ ----
    dl = pd.read_csv(FT / "deletion_all.csv")
    dl = dl[dl.subset.str.startswith("mọi pha bóng")]
    fig, axs = plt.subplots(1, 2, figsize=(12.4, 4.4), sharey=True)
    for ax, k in zip(axs, (1, 2)):
        r = dl[dl.k == k].set_index("method")
        ms, ls = ["oracle", "shapley", "gnnexplainer", "random"], ["Mức tối đa có thể", "Theo Shapley", "Theo GNNExplainer", "Bỏ ngẫu nhiên"]
        hbars(ax, ls, [r.loc[m, "mean_drop"] for m in ms], [DARK, GREEN, GREY, GREY], lambda x: vn(x), xmax=r.loc["oracle", "mean_drop"] * 1.3, size=17)
        ax.set_title(f"Bỏ {k} cầu thủ điểm cao nhất  ·  {int(r.loc['shapley', 'n_graphs']):,} pha bóng".replace(",", "."), fontsize=16.5, fontweight="bold", color=INK, loc="left")
        ax.set_xlabel("Dự đoán ŷ giảm trung bình")
        FACTS[f"del{k}"] = {m: float(r.loc[m, "mean_drop"]) for m in ms} | {"n": int(r.loc["shapley", "n_graphs"])}
    save(fig, "f11_deletion.png")

    # ---- 12. top 10 cầu thủ World Cup ----
    sr = pd.read_csv(W / "season_ranking.csv").sort_values("shap", ascending=False).head(10)
    aw = pd.read_csv(W / "awards_check.csv")
    award = dict(zip(aw.ref_name, aw.award))
    disp = [names[int(p)] for p in sr.player_id]
    fig, ax = plt.subplots(figsize=(8.6, 5.3))
    labels = [f"{i + 1}.  {nm}  ({tm})" for i, (nm, tm) in enumerate(zip(disp, sr.team))]
    hbars(ax, labels, sr.shap.tolist(), [GOLD if nm in award else GREEN for nm in disp], lambda x: vn(x, 1), xmax=sr.shap.max() * 1.2, size=15.5)
    ax.set_xlabel("Tổng điểm Shapley cả giải")
    save(fig, "f12_top10.png")
    FACTS["top10"] = [{"name": nm, "team": tm, "shap": float(s_), "xg_xa": float(x_), "matches": int(m_), "award": award.get(nm)} for nm, tm, s_, x_, m_ in zip(disp, sr.team, sr.shap, sr.xg_xa, sr.matches)]
    FACTS["awards"] = json.loads(aw[["ref_name", "award", "shap_rank", "shap_rank_pos", "position_group", "xg_xa_rank"]].to_json(orient="records", force_ascii=False))
    FACTS["n_ranked"] = int(len(pd.read_csv(W / "season_ranking.csv")))

    # ---- 13. độ hiệu chỉnh (cho slide hạn chế) ----
    cal = [b for b in core["prediction"]["curves"]["calibration"]["gat_42"] if b["n"]]
    fig, ax = plt.subplots(figsize=(5.6, 5.0))
    ax.plot([0, 1], [0, 1], color="#B9C4BE", lw=1.5)
    ax.plot([b["mean_pred"] for b in cal], [b["frac_pos"] for b in cal], "-o", color=GREEN, lw=2.6, ms=8)
    ax.set_xlabel("Mô hình nói"); ax.set_ylabel("Thực tế có sút"); ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.set_aspect("equal")
    ax.set_xticks([0, 0.5, 1], ["0", "0,5", "1"]); ax.set_yticks([0, 0.5, 1], ["0", "0,5", "1"]); ax.grid(color="#E6ECE8", lw=1)
    save(fig, "f13_calibration.png")

    # ---- số liệu còn lại cho chữ trên slide ----
    P = core["provenance"]
    it = pd.read_csv(W / "interaction_summary.csv")
    sa = pd.read_csv(W / "seed_agreement.csv")
    FACTS.update(
        source=P["source"], target={k: P["target"][k] for k in ("n_matches", "n_teams", "n_events", "n_players", "n_possessions", "n_graphs", "n_graphs_with_shot", "pos_rate_graphs", "mean_players_per_graph", "max_players_per_graph")},
        n_coalitions=core["shapley_info"]["n_coalitions"], max_gap=core["shapley_info"]["max_efficiency_gap"],
        checks={"n": core["summary"]["n_checks"], "passed": core["summary"]["n_passed"]}, n_params=P["checkpoints"]["gat_seed42"]["n_parameters"],
        profile={NM[c]: {k: (None if pd.isna(pf.loc[c, k]) else float(pf.loc[c, k])) for k in ("rho_xg_xa", "stability", "stability_ci_low", "stability_ci_high", "sum_ratio", "zero_share", "share_nonfinisher", "rho_buildup_nf", "d_xg_xa_p")} for c in NM},
        shap_euro={"rho_xg_xa": float(pe.loc[sel, "rho_xg_xa"]), "stability": float(pe.loc[sel, "stability"])},
        n_team_matches=int(pf.loc[sel, "n_team_matches"]), nonfinisher_share=float(pf.loc[sel, "nonfinisher_share_of_participants"]),
        seed_agreement=[float(sa.season_p90_spearman.min()), float(sa.season_p90_spearman.max())],
        key_pair={"mean": float(it[it.group.str.startswith("cặp (kiến tạo, sút): tương tác")].mean_interaction.iloc[0]),
                  "share_neg": float(1 - it[it.group.str.startswith("cặp (kiến tạo, sút): tương tác")].share_positive.iloc[0])},
        repro=core["explainer_repro"], generated_at=core["generated_at"])
    (OUT / "facts.json").write_text(json.dumps(FACTS, ensure_ascii=False, indent=1), encoding="utf-8")
    print("hình:", len(list(OUT.glob("*.png"))), "· facts.json")
    print(json.dumps({k: FACTS[k] for k in ("example", "orders", "transfer", "del1")}, ensure_ascii=False, indent=1)[:1800])
