"""Bước 20: đồ thị possession làm mất bao nhiêu thông tin, và việc mất đó có làm GNN dự đoán kém đi không.

Câu hỏi (góp ý của giảng viên hướng dẫn tại buổi vấn đáp): khi 2–3 cầu thủ chuyền qua lại nhiều lần, đồ thị gộp các
đường chuyền lặp thành một cạnh nên mất trình tự. Bước này KHÔNG huấn luyện gì, chỉ đo trên dữ liệu và trên các dự đoán
đã lưu:

  A. Tần suất: bao nhiêu possession có cạnh bị gộp, bao nhiêu đường chuyền mất cạnh riêng, tỉ lệ nén (số đường chuyền /
     số cạnh), và trường hợp cực đoan giảng viên nêu (≤ 3 cầu thủ, ≥ 10 đường chuyền).
  B. Ảnh hưởng: chia possession theo ba mức gộp (xem ``graphs/info_loss.py``) rồi tính AUC của GAT (đồ thị gộp) và của
     VAEP-lite (nhìn từng hành động theo thứ tự) trong từng mức. Nếu gộp là nguyên nhân làm GAT thua VAEP-lite thì khoảng
     cách phải lớn dần theo mức gộp. Khoảng tin cậy: bootstrap theo trận.
  C. Kiểm soát độ dài: mức gộp đi kèm với possession dài, nên lặp lại B trong từng nhóm số đường chuyền.
  D. Thông tin nào bị mất: một mô hình cây (HistGradientBoosting, khớp trên train của Euro, vài giây) trên chính các đặc
     trưng của đồ thị gộp, rồi thêm trạng thái cuối của chuỗi (vị trí bóng ngay trước điểm cắt). Đây là mô hình chẩn đoán,
     không phải mô hình của đồ án.

Dữ liệu: Euro 2024 tập test (GAT và VAEP-lite đều chưa thấy) và toàn bộ World Cup 2022 (cả hai mô hình huấn luyện trên
Euro, lấy từ ``outputs/wc2022/full_test/predictions.csv`` của bước 18).

Dùng: python -X utf8 scripts/20_graph_info_loss.py
Đầu ra (outputs/info_loss/): possession_collapse.csv, collapse_summary.csv, collapse_distribution.csv,
      extreme_cases.csv, auc_by_level.csv, auc_by_length.csv, info_loss.png, summary.json
"""
import json
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve  # noqa: E402
from xai_football.evaluation import auc_roc, average_precision, cluster_bootstrap  # noqa: E402
from xai_football.graphs.info_loss import LEVEL_LABELS, LEVELS, collapse_stats, pass_pairs  # noqa: E402
from xai_football.graphs.possession_graph import iter_possessions_fast  # noqa: E402
from xai_football.graphs.sequence_variants import end_state  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("info_loss")
ROOT = Path(__file__).resolve().parents[1]
SEEDS = (42, 43, 44)
N_BOOT = 2000
MIN_CLASS = 5              # số possession tối thiểu của mỗi lớp để tính AUC cho một nhóm
LENGTH_BINS = [(1, 2, "1–2"), (3, 5, "3–5"), (6, 10, "6–10"), (11, 10_000, "≥ 11")]


# --------------------------------------------------------------------------- #
# A. thống kê gộp theo possession
# --------------------------------------------------------------------------- #
def collapse_table(cfg: dict) -> pd.DataFrame:
    """Một dòng cho mỗi possession DỰNG ĐƯỢC ĐỒ THỊ; kiểm tra số cạnh và số đỉnh khớp đồ thị đã lưu."""
    proc = resolve(cfg, "data.processed_dir")
    events = pd.read_parquet(proc / "events.parquet")
    poss = pd.read_parquet(proc / "possessions.parquet")
    graphs = {}
    for s in ("train", "val", "test"):
        for g in torch.load(proc / "graphs" / f"{s}.pt", weights_only=False):
            graphs[(int(g.match_id), int(g.possession))] = (s, int(g.x.size(0)), int(g.edge_index.size(1)), int(g.y.item()))
    rows = []
    for row, g in iter_possessions_fast(events, poss):
        key = (int(row.match_id), int(row.possession))
        if key not in graphs:
            continue
        split, n_nodes, n_edges, y = graphs[key]
        st = collapse_stats(pass_pairs(g))
        assert st["n_edges"] == n_edges, f"{key}: số cạnh đếm lại {st['n_edges']} khác đồ thị {n_edges}"
        es = end_state(g)                                         # (cầu thủ đang có bóng, x, y) ngay trước điểm cắt
        end = dict(end_x=es[1], end_y=es[2], end_dist_goal=float(np.hypot((1 - es[1]) * 120.0, (es[2] - 0.5) * 80.0) / 120.0)) \
            if es else dict(end_x=np.nan, end_y=np.nan, end_dist_goal=np.nan)
        rows.append(dict(match_id=key[0], possession=key[1], split=split, y=y, n_players=n_nodes, **st, **end))
    df = pd.DataFrame(rows)
    assert len(df) == len(graphs), f"thiếu possession: {len(df)}/{len(graphs)}"
    return df


def summarise(df: pd.DataFrame, name: str) -> dict:
    n = len(df)
    tot_pass = int(df.n_passes.sum())
    extreme = df[(df.n_players <= 3) & (df.n_passes >= 10)]
    out = dict(dataset=name, n_possessions=n, n_passes=tot_pass, n_edges=int(df.n_edges.sum()),
               mean_passes=float(df.n_passes.mean()), median_passes=float(df.n_passes.median()),
               mean_edges=float(df.n_edges.mean()), mean_players=float(df.n_players.mean()),
               share_poss_level0=float((df.level == 0).mean()), share_poss_level1=float((df.level == 1).mean()),
               share_poss_level2=float((df.level == 2).mean()),
               share_passes_merged=float(df.merged_passes.sum() / tot_pass),
               share_passes_in_merged_edges=float(1 - (df.n_edges - df.n_merged_edges).sum() / tot_pass),
               mean_compression=float(df.compression.mean()), median_compression=float(df.compression.median()),
               p90_compression=float(df.compression.quantile(0.90)), max_compression=float(df.compression.max()),
               share_poss_compression_ge_1_5=float((df.compression >= 1.5).mean()),
               share_poss_compression_ge_2=float((df.compression >= 2.0).mean()),
               share_poss_reciprocal=float(df.has_reciprocal.mean()),
               n_extreme_le3players_ge10passes=int(len(extreme)), share_extreme=float(len(extreme) / n),
               n_poss_ge10_passes=int((df.n_passes >= 10).sum()),
               min_players_when_ge10_passes=int(df.loc[df.n_passes >= 10, "n_players"].min()) if (df.n_passes >= 10).any() else 0,
               max_passes_when_le3_players=int(df.loc[df.n_players <= 3, "n_passes"].max()),
               max_multiplicity=int(df.max_multiplicity.max()),
               n_two_player_graphs=int((df.n_players == 2).sum()),
               max_passes_two_player_graph=int(df.loc[df.n_players == 2, "n_passes"].max()) if (df.n_players == 2).any() else 0)
    return out


def distribution(df: pd.DataFrame, name: str) -> pd.DataFrame:
    """Phân phối tỉ lệ nén theo khoảng."""
    edges = [1.0, 1.0001, 1.25, 1.5, 2.0, 3.0, np.inf]
    labels = ["= 1 (không gộp)", "(1; 1,25)", "[1,25; 1,5)", "[1,5; 2)", "[2; 3)", "≥ 3"]
    cat = pd.cut(df.compression, bins=edges, labels=labels, right=False)
    t = df.groupby(cat, observed=False).agg(n_possessions=("y", "size"), shot_rate=("y", "mean"),
                                           mean_passes=("n_passes", "mean"), mean_edges=("n_edges", "mean")).reset_index()
    t.insert(0, "dataset", name)
    t["share"] = t.n_possessions / len(df)
    return t.rename(columns={"compression": "compression_bin"})


# --------------------------------------------------------------------------- #
# B, C. AUC theo mức gộp
# --------------------------------------------------------------------------- #
def gat_auc(y, P, fn) -> float:
    """Trung bình độ đo qua các seed của GAT (P [n, số seed])."""
    return float(np.mean([fn(y, P[:, j]) for j in range(P.shape[1])]))


def auc_block(d: pd.DataFrame, gat_cols: list[str], vaep_col: str, label: dict) -> dict:
    """AUC của GAT và VAEP-lite trên tập con ``d`` kèm khoảng tin cậy bootstrap theo trận cho hiệu VAEP − GAT."""
    y, P, s = d.y.to_numpy(float), d[gat_cols].to_numpy(float), d[vaep_col].to_numpy(float)
    if len(d) == 0:
        return dict(**label, n=0, n_pos=0)
    out = dict(**label, n=len(d), n_pos=int(y.sum()), shot_rate=float(y.mean()), n_matches=int(d.match_id.nunique()),
               mean_passes=float(d.n_passes.mean()), mean_compression=float(d.compression.mean()))
    if y.sum() < MIN_CLASS or (len(y) - y.sum()) < MIN_CLASS:
        return out
    out.update(gat_auc_roc=gat_auc(y, P, auc_roc), vaep_auc_roc=auc_roc(y, s),
               gat_auc_pr=gat_auc(y, P, average_precision), vaep_auc_pr=average_precision(y, s))
    out["gap_auc_roc"] = out["vaep_auc_roc"] - out["gat_auc_roc"]
    out["gap_auc_pr"] = out["vaep_auc_pr"] - out["gat_auc_pr"]
    stat = lambda i: [auc_roc(y[i], s[i]) - gat_auc(y[i], P[i], auc_roc), gat_auc(y[i], P[i], auc_roc), auc_roc(y[i], s[i])]
    b = cluster_bootstrap(d.match_id.to_numpy(), stat, n_boot=N_BOOT)
    b = b[~np.isnan(b).any(1)]
    for j, k in enumerate(("gap_auc_roc", "gat_auc_roc", "vaep_auc_roc")):
        out[f"{k}_ci_low"], out[f"{k}_ci_high"] = np.percentile(b[:, j], [2.5, 97.5]).tolist()
    return out


def gap_difference(d: pd.DataFrame, gat_cols: list[str], vaep_col: str, mask_a: np.ndarray, mask_b: np.ndarray) -> dict:
    """Hiệu của khoảng cách (VAEP − GAT về AUC-ROC) giữa nhóm A và nhóm B, bootstrap theo trận trên cùng lần lấy mẫu."""
    y, P, s = d.y.to_numpy(float), d[gat_cols].to_numpy(float), d[vaep_col].to_numpy(float)

    def gap(i):
        return auc_roc(y[i], s[i]) - gat_auc(y[i], P[i], auc_roc)

    def stat(i):
        return gap(i[mask_a[i]]) - gap(i[mask_b[i]])
    point = gap(np.flatnonzero(mask_a)) - gap(np.flatnonzero(mask_b))
    b = cluster_bootstrap(d.match_id.to_numpy(), stat, n_boot=N_BOOT).ravel()
    b = b[~np.isnan(b)]
    lo, hi = np.percentile(b, [2.5, 97.5])
    return dict(diff=float(point), ci_low=float(lo), ci_high=float(hi),
                p_boot=float(2 * min((b <= 0).mean(), (b >= 0).mean())))


def stratified_merge_effect(d: pd.DataFrame, gat_cols: list[str], vaep_col: str) -> dict:
    """Ảnh hưởng RIÊNG của việc gộp cạnh khi đã giữ nguyên số đường chuyền.

    Trong từng nhóm số đường chuyền có đủ cả possession "có gộp" lẫn "không gộp" (mỗi bên ≥ MIN_CLASS dương và âm):
    hiệu = khoảng cách (VAEP − GAT) của bên có gộp trừ bên không gộp. Trả trung bình có trọng số (theo số possession
    có gộp của nhóm) cùng khoảng tin cậy bootstrap theo trận. Dương = gộp làm GAT thua thêm; ≈ 0 = không thêm."""
    y, P, s = d.y.to_numpy(float), d[gat_cols].to_numpy(float), d[vaep_col].to_numpy(float)
    merged, npass = (d.level == 2).to_numpy(), d.n_passes.to_numpy()
    enough = lambda m: y[m].sum() >= MIN_CLASS and (m.sum() - y[m].sum()) >= MIN_CLASS
    bins = [(lo, hi, lab) for lo, hi, lab in LENGTH_BINS
            if enough((npass >= lo) & (npass <= hi) & merged) and enough((npass >= lo) & (npass <= hi) & ~merged)]
    w = np.array([((npass >= lo) & (npass <= hi) & merged).sum() for lo, hi, _ in bins], dtype=float)
    w /= w.sum()

    def gap(i):
        return auc_roc(y[i], s[i]) - gat_auc(y[i], P[i], auc_roc)

    def stat(i):
        out = 0.0
        for (lo, hi, _), wb in zip(bins, w):
            b = (npass[i] >= lo) & (npass[i] <= hi)
            out += wb * (gap(i[b & merged[i]]) - gap(i[b & ~merged[i]]))
        return out
    point = stat(np.arange(len(y)))
    b = cluster_bootstrap(d.match_id.to_numpy(), stat, n_boot=N_BOOT).ravel()
    b = b[~np.isnan(b)]
    lo_, hi_ = np.percentile(b, [2.5, 97.5])
    return dict(diff=float(point), ci_low=float(lo_), ci_high=float(hi_), bins=[lab for *_, lab in bins],
                weights=w.round(4).tolist(), n_boot_valid=int(len(b)),
                p_boot=float(2 * min((b <= 0).mean(), (b >= 0).mean())))


def analyse(d: pd.DataFrame, name: str, gat_cols: list[str], vaep_col: str):
    rows = [auc_block(d, gat_cols, vaep_col, dict(dataset=name, group="tất cả", level=-1))]
    for lv, code in LEVELS.items():
        rows.append(auc_block(d[d.level == lv], gat_cols, vaep_col, dict(dataset=name, group=LEVEL_LABELS[lv], level=lv)))
    by_level = pd.DataFrame(rows)
    lv, npass = d.level.to_numpy(), d.n_passes.to_numpy()
    tests = {"gop_canh_tru_khong_lap": gap_difference(d, gat_cols, vaep_col, lv == 2, lv == 0),
             "gop_canh_tru_con_lai": gap_difference(d, gat_cols, vaep_col, lv == 2, lv != 2),
             # độ dài, trong các possession KHÔNG có cạnh nào bị gộp: ≥ 6 đường chuyền trừ 1–2 đường chuyền
             "dai_tru_ngan_trong_khong_gop": gap_difference(d, gat_cols, vaep_col, (lv != 2) & (npass >= 6),
                                                              (lv != 2) & (npass <= 2)),
             # gộp, khi đã giữ nguyên số đường chuyền
             "gop_khi_cung_do_dai": stratified_merge_effect(d, gat_cols, vaep_col)}
    rows = []
    for lo, hi, lab in LENGTH_BINS:
        sub = d[(d.n_passes >= lo) & (d.n_passes <= hi)]
        for merged, mlab in ((False, "không gộp"), (True, "có gộp")):
            rows.append(auc_block(sub[(sub.level == 2) == merged], gat_cols, vaep_col,
                                  dict(dataset=name, n_passes_bin=lab, merged=mlab)))
    return by_level, pd.DataFrame(rows), tests


# --------------------------------------------------------------------------- #
# D. thông tin nào bị mất: mô hình cây trên chính các đặc trưng của đồ thị gộp
# --------------------------------------------------------------------------- #
def pooled_features(cfg: dict) -> pd.DataFrame:
    """Mỗi đồ thị gộp → một vector: u (17) + trung bình / lớn nhất / nhỏ nhất của 18 đặc trưng đỉnh + trung bình / lớn nhất
    của 9 đặc trưng cạnh. Đây là mọi con số mà GNN được thấy, bỏ đi cấu trúc ai chuyền cho ai."""
    proc = resolve(cfg, "data.processed_dir")
    rows = []
    for s in ("train", "val", "test"):
        for g in torch.load(proc / "graphs" / f"{s}.pt", weights_only=False):
            v = torch.cat([g.u.view(-1), g.x.mean(0), g.x.max(0).values, g.x.min(0).values,
                           g.edge_attr.mean(0), g.edge_attr.max(0).values]).numpy()
            rows.append([int(g.match_id), int(g.possession), *v.tolist()])
    return pd.DataFrame(rows, columns=["match_id", "possession", *[f"f{i}" for i in range(len(rows[0]) - 2)]])


def end_state_diagnostic(te: pd.DataFrame, tw: pd.DataFrame, fe: pd.DataFrame, fw: pd.DataFrame,
                         de: pd.DataFrame, dw: pd.DataFrame, gat_cols: list[str]) -> pd.DataFrame:
    """Khớp HistGradientBoosting trên train của Euro với ba bộ đặc trưng rồi đo trên Euro test và World Cup:
       A = đặc trưng của đồ thị gộp; B = A + trạng thái cuối (vị trí bóng ngay trước điểm cắt); C = chỉ trạng thái cuối.
    Nếu A ngang GAT còn B tiến sát VAEP-lite thì thông tin thiếu nằm ở BIỂU DIỄN (đồ thị gộp không chứa trạng thái cuối),
    không phải ở việc GNN học kém."""
    from sklearn.ensemble import HistGradientBoostingClassifier

    END = ["end_x", "end_y", "end_dist_goal"]
    e = te.merge(fe, on=["match_id", "possession"])
    w = tw.merge(fw, on=["match_id", "possession"])
    fcols = [c for c in fe.columns if c.startswith("f")]
    sets = {"A. Đặc trưng của đồ thị gộp (không cấu trúc)": fcols, "B. A + trạng thái cuối của chuỗi": fcols + END,
            "C. Chỉ trạng thái cuối (3 số)": END}
    tr = e[e.split == "train"]
    evals = {"Euro 2024 (test)": (e[e.split == "test"], de, "vaep_sum"), "World Cup 2022": (w, dw, "vaep_euro")}
    rows = []
    for name, cols in sets.items():
        m = HistGradientBoostingClassifier(random_state=42).fit(tr[cols], tr.y)
        for ds, (d, ref, _) in evals.items():
            p = m.predict_proba(d[cols])[:, 1]
            for lab, mask in [("tất cả", np.ones(len(d), bool))] + [(b, ((d.n_passes >= lo) & (d.n_passes <= hi)).to_numpy())
                                                                   for lo, hi, b in LENGTH_BINS]:
                rows.append(dict(model=name, dataset=ds, n_passes_bin=lab, n=int(mask.sum()),
                                 auc_roc=auc_roc(d.y[mask], p[mask]), auc_pr=average_precision(d.y[mask], p[mask])))
    for ds, (d, ref, vcol) in evals.items():                      # mốc: GAT (đồ thị gộp) và VAEP-lite trên cùng possession
        y, P, s = ref.y.to_numpy(float), ref[gat_cols].to_numpy(float), ref[vcol].to_numpy(float)
        for lab, mask in [("tất cả", np.ones(len(ref), bool))] + [(b, ((ref.n_passes >= lo) & (ref.n_passes <= hi)).to_numpy())
                                                                 for lo, hi, b in LENGTH_BINS]:
            rows.append(dict(model="GAT trên đồ thị gộp (3 seed)", dataset=ds, n_passes_bin=lab, n=int(mask.sum()),
                             auc_roc=gat_auc(y[mask], P[mask], auc_roc), auc_pr=gat_auc(y[mask], P[mask], average_precision)))
            rows.append(dict(model="VAEP-lite", dataset=ds, n_passes_bin=lab, n=int(mask.sum()),
                             auc_roc=auc_roc(y[mask], s[mask]), auc_pr=average_precision(y[mask], s[mask])))
    return pd.DataFrame(rows)


def figure(summ: pd.DataFrame, by_level: pd.DataFrame, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink, muted, c_gat, c_vaep = "#1F2937", "#6B7280", "#eda100", "#eb6834"
    shades = ["#9CA3AF", "#5B8DB8", "#1F4E79"]
    names = list(summ.dataset)
    fig, axes = plt.subplots(1, 1 + len(names), figsize=(4.6 * (1 + len(names)), 4.3), facecolor="white")
    ax = axes[0]
    left = np.zeros(len(names))
    for lv in LEVELS:
        w = summ[f"share_poss_level{lv}"].to_numpy() * 100
        ax.barh(names, w, left=left, color=shades[lv], edgecolor="white", linewidth=1.5, label=LEVEL_LABELS[lv])
        for i, (l, ww) in enumerate(zip(left, w)):
            ax.text(l + ww / 2, i, f"{ww:.0f}%", ha="center", va="center", fontsize=9, color="white" if lv else ink)
        left += w
    ax.set_xlim(0, 100); ax.set_xlabel("% possession", fontsize=9, color=muted)
    ax.set_title("Mức gộp của đồ thị possession", fontsize=10, color=ink, loc="left")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=1, fontsize=8, frameon=False)
    for a, name in zip(axes[1:], names):
        t = by_level[(by_level.dataset == name) & (by_level.level >= 0)].sort_values("level")
        x = np.arange(len(t))
        for off, col, c, lab in ((-0.18, "gat_auc_roc", c_gat, "GAT (đồ thị gộp)"), (0.18, "vaep_auc_roc", c_vaep, "VAEP-lite (chuỗi hành động)")):
            v = t[col].to_numpy()
            err = np.vstack([v - t[f"{col}_ci_low"].to_numpy(), t[f"{col}_ci_high"].to_numpy() - v])
            a.bar(x + off, v, 0.34, color=c, label=lab, yerr=err, error_kw=dict(ecolor=ink, lw=0.9, capsize=2))
            for xi, vi in zip(x + off, v):
                a.text(xi, 0.705, f"{vi:.3f}", ha="center", va="bottom", fontsize=8, color="white")
        a.set_xticks(x, [f"Không lặp\n(n = {t.n.iloc[0]})", f"Lặp người chuyền\n(n = {t.n.iloc[1]})",
                         f"Có cạnh bị gộp\n(n = {t.n.iloc[2]})"], fontsize=8, color=ink)
        a.set_ylim(0.70, 1.0); a.set_ylabel("AUC-ROC", fontsize=9, color=muted)
        a.set_title(f"{name}: AUC-ROC theo mức gộp", fontsize=10, color=ink, loc="left")
        a.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2, fontsize=8, frameon=False)
    for a in axes:
        a.grid(axis="x" if a is axes[0] else "y", color="#E5E7EB", lw=0.8); a.set_axisbelow(True)
        for s in ("top", "right"):
            a.spines[s].set_visible(False)
        a.tick_params(length=0, colors=muted)
    fig.tight_layout(); fig.savefig(path, dpi=160); plt.close(fig)


if __name__ == "__main__":
    cfg_e, cfg_w = load_config(str(ROOT / "config.yaml")), load_config(str(ROOT / "config_wc2022.yaml"))
    out_e, out_w = resolve(cfg_e, "outputs_dir"), resolve(cfg_w, "outputs_dir")
    odir = out_e / "info_loss"
    odir.mkdir(parents=True, exist_ok=True)

    # ---------------- A ----------------
    te = collapse_table(cfg_e).assign(dataset="Euro 2024")
    tw = collapse_table(cfg_w).assign(dataset="World Cup 2022")
    log.info("Euro 2024: %d possession có đồ thị; World Cup 2022: %d", len(te), len(tw))
    pd.concat([te, tw]).to_csv(odir / "possession_collapse.csv", index=False)
    summ = pd.DataFrame([summarise(te, "Euro 2024 (mọi split)"), summarise(te[te.split == "test"], "Euro 2024 (test)"),
                         summarise(tw, "World Cup 2022")])
    summ.to_csv(odir / "collapse_summary.csv", index=False)
    pd.concat([distribution(te, "Euro 2024 (mọi split)"), distribution(tw, "World Cup 2022")]).to_csv(
        odir / "collapse_distribution.csv", index=False)
    ext = pd.concat([te, tw])
    ext = ext[(ext.n_players <= 3) & (ext.n_passes >= 10)].sort_values("n_passes", ascending=False)
    ext.to_csv(odir / "extreme_cases.csv", index=False)

    # ---------------- B, C ----------------
    pe = pd.read_csv(out_e / "gnn_predictions.csv")
    pe = pe[(pe.model == "gat") & (pe.split == "test")].pivot(index=["match_id", "possession"], columns="seed", values="y_hat")
    pe.columns = [f"gat_{c}" for c in pe.columns]
    ve = pd.read_csv(out_e / "vaep_possession_scores.csv")[["match_id", "possession", "vaep_sum"]]
    de = te[te.split == "test"].merge(pe.reset_index(), on=["match_id", "possession"]).merge(ve, on=["match_id", "possession"])
    assert len(de) == (te.split == "test").sum(), "Euro test: thiếu dự đoán"
    pw = pd.read_csv(out_w / "full_test" / "predictions.csv")[["match_id", "possession", *[f"gat_{s}" for s in SEEDS], "vaep_euro"]]
    dw = tw.merge(pw, on=["match_id", "possession"])
    assert len(dw) == len(tw), "World Cup: thiếu dự đoán"
    gat_cols = [f"gat_{s}" for s in SEEDS]
    lv_e, len_e, test_e = analyse(de, "Euro 2024 (test)", gat_cols, "vaep_sum")
    lv_w, len_w, test_w = analyse(dw, "World Cup 2022", gat_cols, "vaep_euro")
    by_level, by_len = pd.concat([lv_e, lv_w]), pd.concat([len_e, len_w])
    by_level.to_csv(odir / "auc_by_level.csv", index=False)
    by_len.to_csv(odir / "auc_by_length.csv", index=False)

    # ---------------- D ----------------
    diag = end_state_diagnostic(te, tw, pooled_features(cfg_e), pooled_features(cfg_w), de, dw, gat_cols)
    diag.to_csv(odir / "end_state_diagnostic.csv", index=False)
    figure(summ[summ.dataset != "Euro 2024 (mọi split)"].assign(dataset=["Euro 2024 (test)", "World Cup 2022"]),
           by_level, odir / "info_loss.png")
    (odir / "summary.json").write_text(json.dumps(
        {"n_boot": N_BOOT, "gap_tests": {"Euro 2024 (test)": test_e, "World Cup 2022": test_w},
         "collapse": summ.to_dict(orient="records")}, ensure_ascii=False, indent=2), encoding="utf-8")

    f3 = lambda v: f"{v:.3f}"
    print("\n=== A. Mức gộp ===")
    print(summ.T.to_string(float_format=f3, header=False))
    print("\n=== Trường hợp cực đoan (≤ 3 cầu thủ, ≥ 10 đường chuyền) ===")
    print(ext[["dataset", "match_id", "possession", "n_players", "n_passes", "n_edges", "compression", "y"]].head(10).to_string(index=False))
    show = ["dataset", "group", "n", "shot_rate", "mean_passes", "gat_auc_roc", "vaep_auc_roc", "gap_auc_roc",
            "gap_auc_roc_ci_low", "gap_auc_roc_ci_high", "gat_auc_pr", "vaep_auc_pr"]
    print("\n=== B. AUC theo mức gộp (hiệu = VAEP-lite − GAT) ===")
    print(by_level[show].to_string(index=False, float_format=f3))
    print("\nHiệu của khoảng cách giữa các mức:", json.dumps({"Euro": test_e, "WC": test_w}, ensure_ascii=False, indent=1))
    print("\n=== C. Kiểm soát số đường chuyền ===")
    print(by_len[["dataset", "n_passes_bin", "merged", "n", "n_pos", "gat_auc_roc", "vaep_auc_roc", "gap_auc_roc",
                  "gap_auc_roc_ci_low", "gap_auc_roc_ci_high"]].to_string(index=False, float_format=f3))
    print("\n=== D. Mô hình cây trên đặc trưng của đồ thị gộp, có và không có trạng thái cuối (AUC-ROC) ===")
    print(diag.pivot_table(index=["dataset", "model"], columns="n_passes_bin", values="auc_roc", sort=False)
              [["tất cả", *[b for *_, b in LENGTH_BINS]]].to_string(float_format=f3))
    print("\nAUC-PR:")
    print(diag[diag.n_passes_bin == "tất cả"].pivot_table(index="model", columns="dataset", values="auc_pr", sort=False).to_string(float_format=f3))
    print(f"\nKết quả lưu tại {odir}")
