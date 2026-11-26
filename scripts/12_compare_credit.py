"""Bước 12: so sánh điểm Shapley của cầu thủ với các cách ghi công khác.

Các cách được so (đều là điểm theo (trận, đội, cầu thủ)):
  Shapley chính xác (2 hàm giá trị × 2 đường cơ sở), điểm GNNExplainer và đối chứng mask đều (bước 09),
  PageRank, cách kết hợp centrality + GNNExplainer (bước 09), đóng góp xT, đóng góp VAEP-lite,
  xGChain và xGBuildup (tính ở đây từ dữ liệu sự kiện).

Phân tích:
  A. Tương quan Spearman với xG + xA theo (trận, đội). Biến thể Shapley được CHỌN TRÊN VAL, kết luận trên test;
     kiểm định ghép cặp (bootstrap 2000 lần + Wilcoxon) giữa Shapley được chọn và từng cách khác.
  B. Độ ổn định: cầu thủ ≥ 4 trận, Spearman giữa điểm/90 phút ở các trận lẻ và các trận chẵn.
  C. Phép thử xoá cầu thủ trên possession test: bỏ 1 hoặc 2 người quan trọng nhất theo từng cách, đo mức giảm ŷ.
  D. Hình thác nước chia công cho các possession test dẫn đến bàn thắng.

Dùng: python -X utf8 scripts/12_compare_credit.py [config.yaml] [--source-config config.yaml]
      Với giải ngoài (World Cup 2022) truyền --source-config: biến thể Shapley lấy theo lựa chọn của giải nguồn,
      mọi (trận, đội) của giải ngoài đều là dữ liệu chưa từng thấy.
Đầu ra (outputs/shapley/): credit_comparison.csv, variant_selection.csv, selection.json, stability.csv,
      deletion_test.csv, deletion_per_graph.csv, waterfall_*.png, waterfall_examples.csv, player_match_all.csv
"""
import argparse
import json
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve, set_seed  # noqa: E402
from xai_football.credit import (KEY, chain_scores, deletion_drops, paired_test, per_team_rho,  # noqa: E402
                                 split_half_stability)
from xai_football.explain.shapley import coalition_values, shapley_from_values  # noqa: E402
from xai_football.hybrid import mean_spearman  # noqa: E402
from xai_football.models.gnn import load_model  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("credit")

SHAP_VARIANTS = {
    "shap_remove": "Shapley – xoá cầu thủ, v(∅) = mô hình chỉ còn bối cảnh",
    "shap_remove_prior": "Shapley – xoá cầu thủ, v(∅) = tỉ lệ nền",
    "shap_mean": "Shapley – thay bằng trung bình, v(∅) = mọi cầu thủ trung bình",
    "shap_mean_prior": "Shapley – thay bằng trung bình, v(∅) = tỉ lệ nền",
}
OTHERS = {
    "xai_norm": "GNNExplainer (trọng số cạnh quy về cầu thủ)",
    "xai_uniform_norm": "Đối chứng: mask đều (không dùng explainer)",
    "involvement_norm": "Đối chứng: Σ ŷ các possession tham gia",
    "hc": "Kết hợp centrality + GNNExplainer (α* từ bước 09)",
    "c_norm": "PageRank trên mạng chuyền bóng cả trận",
    "xt_contrib": "Đóng góp xT",
    "vaep_contrib": "Đóng góp VAEP-lite",
    "xgchain": "xGChain",
    "xgbuildup": "xGBuildup",
}
TARGET = "xg_xa"
INK, MUTED, POS, NEG, BASE = "#1F2937", "#6B7280", "#1F7A5C", "#C2571A", "#9CA3AF"


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default=None)
    ap.add_argument("--source-config", default=None, help="config của giải nguồn (mô hình + lựa chọn biến thể)")
    ap.add_argument("--arch", default="gat", choices=["gat", "gcn"])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--n-waterfall", type=int, default=3)
    return ap.parse_args()


def display_names(events: pd.DataFrame, raw_dir: Path) -> dict[int, str]:
    """player_id → tên hiển thị: biệt danh trong bảng đội hình của StatsBomb nếu có, không thì họ tên đầy đủ."""
    names = events.dropna(subset=["player_id"]).drop_duplicates("player_id").set_index("player_id")["player"].to_dict()
    names = {int(k): str(v) for k, v in names.items()}
    if (raw_dir / "lineups").exists():
        lu = pd.read_parquet(raw_dir / "lineups").dropna(subset=["nickname"]).drop_duplicates("player_id")
        names.update({int(k): str(v) for k, v in zip(lu.player_id, lu.nickname)})
    return names


# --------------------------------------------------------------------------- #
# C. Phép thử xoá cầu thủ
# --------------------------------------------------------------------------- #
def explainer_node_scores(edge: pd.DataFrame) -> dict:
    """(match_id, possession) → {player_id: Σ w_e các cạnh gắn với cầu thủ} (vòng lặp tự thân chỉ tính một lần)."""
    a = edge[["match_id", "possession", "src_player_id", "w_e"]].rename(columns={"src_player_id": "player_id"})
    b = edge.loc[edge.src_player_id != edge.dst_player_id, ["match_id", "possession", "dst_player_id", "w_e"]]
    b = b.rename(columns={"dst_player_id": "player_id"})
    s = pd.concat([a, b]).groupby(["match_id", "possession", "player_id"])["w_e"].sum()
    out: dict = {}
    for (m, p, pid), w in s.items():
        out.setdefault((int(m), int(p)), {})[int(pid)] = float(w)
    return out


def deletion_test(model, norm, graphs, edge: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Trả (bảng theo đồ thị, bảng giá trị v theo đồ thị để vẽ thác nước)."""
    node_w = explainer_node_scores(edge)
    rows, tables = [], {}
    for g in graphs:
        n = int(g.x.size(0))
        key = (int(g.match_id), int(g.possession))
        v = {m: coalition_values(model, norm, g, mode=m) for m in ("remove", "mean")}
        phi = {m: shapley_from_values(v[m]) for m in v}
        tables[key] = (g, v, phi)
        w = node_w.get(key, {})
        scores = {"shapley_remove": phi["remove"], "shapley_mean": phi["mean"],
                  "gnnexplainer": np.array([w.get(int(p), 0.0) for p in g.player_ids.tolist()])}
        for k in (1, 2):
            if n < k + 2:                         # sau khi bỏ k người phải còn ≥ 2 cầu thủ
                continue
            for m in v:
                d = deletion_drops(v[m], scores, k)
                rows.append({"match_id": key[0], "possession": key[1], "n_players": n, "k": k, "value_fn": m,
                             "y_hat": float(v[m][-1]), **d})
    return pd.DataFrame(rows), tables


def summarise_deletion(per_graph: pd.DataFrame) -> pd.DataFrame:
    methods = [c for c in per_graph.columns if c not in ("match_id", "possession", "n_players", "k", "value_fn", "y_hat")]
    rows = []
    for subset, d0 in (("mọi possession test", per_graph), ("possession có ŷ ≥ 0,5", per_graph[per_graph.y_hat >= 0.5])):
        for (k, m), d in d0.groupby(["k", "value_fn"]):
            for meth in methods:
                diff = d[meth] - d["random"]
                rows.append({"subset": subset, "k": k, "value_fn": m, "method": meth, "n_graphs": len(d),
                             "mean_drop": d[meth].mean(), "mean_drop_minus_random": diff.mean(),
                             "frac_ge_random": float((diff >= -1e-12).mean())})
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- #
# D. Hình thác nước
# --------------------------------------------------------------------------- #
def waterfall(g, v: np.ndarray, phi: np.ndarray, names: dict, title: str, path: Path) -> pd.DataFrame:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    pids = g.player_ids.tolist()
    labels = ["v(∅): chưa có cầu thủ nào"] + [str(names.get(int(p), p)) for p in pids] + ["ŷ: dự đoán của GNN"]
    start = np.concatenate([[0.0], v[0] + np.concatenate([[0.0], np.cumsum(phi)[:-1]]), [0.0]])
    width = np.concatenate([[v[0]], phi, [v[-1]]])
    colors = [BASE] + [POS if p >= 0 else NEG for p in phi] + [INK]
    fig, ax = plt.subplots(figsize=(8.2, 0.52 * len(labels) + 1.5))
    ypos = np.arange(len(labels))[::-1]
    ax.barh(ypos, width, left=start, color=colors, height=0.62, edgecolor="white", linewidth=1.5)
    ends = start + width
    for i in range(len(labels) - 1):                               # đường nối giữa các bậc
        ax.plot([ends[i], ends[i]], [ypos[i] - 0.31, ypos[i + 1] + 0.31], color=MUTED, lw=0.8, ls=":")
    span = max(ends.max(), start.max()) - min(0.0, ends.min(), start.min())
    for i, (s, w) in enumerate(zip(start, width)):
        txt = f"{w:.3f}" if i in (0, len(labels) - 1) else f"{w:+.3f}"
        ax.text(max(s, s + w) + 0.012 * span, ypos[i], txt, va="center", ha="left", fontsize=9, color=INK)
    ax.set_yticks(ypos, labels, fontsize=9, color=INK)
    ax.set_xlabel("Xác suất possession dẫn đến cú sút", fontsize=9, color=MUTED)
    ax.set_xlim(min(0.0, ends.min(), start.min()) - 0.02 * span, max(ends.max(), start.max()) + 0.12 * span)
    ax.grid(axis="x", color="#E5E7EB", lw=0.8); ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#D1D5DB"); ax.tick_params(axis="both", length=0, colors=MUTED)
    ax.set_title(title, fontsize=10, color=INK, loc="left")
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=POS, label="làm tăng xác suất"), Patch(color=NEG, label="làm giảm xác suất")],
              loc="upper right", bbox_to_anchor=(1.0, -0.09), ncol=2, fontsize=8, frameon=False)
    fig.tight_layout(); fig.savefig(path, dpi=160); plt.close(fig)
    return pd.DataFrame({"match_id": int(g.match_id), "possession": int(g.possession), "team": str(g.team),
                         "player_id": pids, "player": [names.get(int(p), str(p)) for p in pids], "phi": phi,
                         "v_empty": v[0], "y_hat": v[-1]})


# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    args = parse_args()
    cfg = load_config(args.config)
    external = args.source_config is not None
    src_cfg = load_config(args.source_config) if external else cfg
    set_seed(cfg["seed"])
    torch.set_grad_enabled(False)
    proc, out = resolve(cfg, "data.processed_dir"), resolve(cfg, "outputs_dir")
    sdir = out / "shapley"
    events = pd.read_parquet(proc / "events.parquet")

    df = pd.read_csv(sdir / "player_match_scores.csv")
    df["player_id"] = df["player_id"].astype("int64")
    df = df.merge(chain_scores(events), on=KEY, how="left")
    df[["xgchain", "xgbuildup"]] = df[["xgchain", "xgbuildup"]].fillna(0.0)
    df.to_csv(sdir / "player_match_all.csv", index=False)
    others = {c: n for c, n in OTHERS.items() if c in df.columns}

    # ---------------- A. chọn biến thể trên val, so sánh trên test ----------------
    if external:
        sel = json.loads((resolve(src_cfg, "outputs_dir") / "shapley" / "selection.json").read_text(encoding="utf-8"))["selected"]
        eval_df, eval_name = df, "mọi trận (giải ngoài, chưa từng thấy)"
    else:
        val = df[df.split == "val"]
        rows = []
        for c, name in SHAP_VARIANTS.items():
            m, s, n = mean_spearman(val, c, TARGET)
            mt, st, nt = mean_spearman(df[df.split == "test"], c, TARGET)
            rows.append({"column": c, "variant": name, "rho_val_mean": m, "rho_val_std": s, "n_val": n,
                         "rho_test_mean": mt, "rho_test_std": st, "n_test": nt})
        vs = pd.DataFrame(rows)
        sel = str(vs.loc[vs.rho_val_mean.idxmax(), "column"])
        vs["selected_on_val"] = vs.column == sel
        vs.to_csv(sdir / "variant_selection.csv", index=False)
        (sdir / "selection.json").write_text(json.dumps({"selected": sel, "criterion": "Spearman với xG + xA trên val"},
                                                        ensure_ascii=False, indent=2), encoding="utf-8")
        print("\n=== Chọn biến thể Shapley trên val ===")
        print(vs.drop(columns="variant").to_string(index=False, float_format=lambda v: f"{v:.3f}"))
        eval_df, eval_name = df[df.split == "test"], "test"
    log.info("Biến thể Shapley dùng để kết luận: %s", sel)

    rho_sel = per_team_rho(eval_df, sel, TARGET)
    rows = []
    for c, name in {**SHAP_VARIANTS, **others}.items():
        m, s, n = mean_spearman(eval_df, c, TARGET)
        mb, _, _ = mean_spearman(eval_df, c, "xgbuildup") if c != "xgbuildup" else (np.nan, 0, 0)
        row = {"method": name, "column": c, "is_selected_shapley": c == sel, "rho_mean": m, "rho_std": s,
               "n_team_matches": n, "rho_vs_xgbuildup": mb}
        if c != sel:
            row.update({f"shapley_minus_this_{k}": v for k, v in paired_test(rho_sel, per_team_rho(eval_df, c, TARGET)).items()})
        rows.append(row)
    comp = pd.DataFrame(rows)
    comp.to_csv(sdir / "credit_comparison.csv", index=False)
    print(f"\n=== Spearman với xG + xA theo (trận, đội) – {eval_name} ===")
    print(comp.drop(columns="method").to_string(index=False, float_format=lambda v: f"{v:.3f}"))

    # ---------------- B. độ ổn định ----------------
    # Mỗi cách chấm được đo trên điểm CỘNG DỒN gốc của nó rồi quy về 90 phút. Ba cột *_norm của bước 09 đã chuẩn hoá
    # min-max trong (trận, đội): chia chúng cho số phút làm méo thứ hạng và hạ thấp độ ổn định một cách giả tạo
    # (rà soát 25/11/2026: GNNExplainer 0.65 khi đo trên xai_norm, 0.75 khi đo trên xai_raw). PageRank và điểm kết hợp
    # không phải điểm cộng dồn nên lấy trung bình theo trận, không quy về 90 phút.
    STAB_SOURCE = {"xai_norm": "xai_raw", "xai_uniform_norm": "xai_uniform_raw", "involvement_norm": "involvement_raw"}
    NOT_ADDITIVE = {"c_norm", "hc"}
    keys = [*SHAP_VARIANTS, *others, TARGET]
    src = {k: (STAB_SOURCE[k] if STAB_SOURCE.get(k) in df.columns else k) for k in keys}
    stab = split_half_stability(df, list(src.values()), per90={v for k, v in src.items() if k not in NOT_ADDITIVE})
    stab.insert(1, "source_column", stab["column"])
    stab["column"] = keys
    stab["method"] = stab.column.map({**SHAP_VARIANTS, **others, TARGET: "xG + xA (nhãn)"})
    # bản cũ (đo trên cột đã chuẩn hoá, quy mọi cột về 90 phút) – giữ để đối chiếu trước / sau
    old = split_half_stability(df, keys).set_index("column")["rho_split_half"]
    stab["rho_split_half_normalised_per90"] = stab.column.map(old)
    stab.to_csv(sdir / "stability.csv", index=False)
    print("\n=== Độ ổn định (trận lẻ so với trận chẵn, cầu thủ ≥ 4 trận, điểm / 90 phút) ===")
    print(stab.drop(columns="method").to_string(index=False, float_format=lambda v: f"{v:.3f}"))

    # ---------------- C. xoá cầu thủ ----------------
    model, norm, _ = load_model(resolve(src_cfg, "outputs_dir") / "models" / f"{args.arch}_seed{args.seed}.pt")
    graphs = torch.load(proc / "graphs" / "test.pt", weights_only=False)
    edge = pd.read_parquet(out / "explanations" / f"edge_importance_{args.arch}.parquet")
    per_graph, tables = deletion_test(model, norm, graphs, edge)
    per_graph.to_csv(sdir / "deletion_per_graph.csv", index=False)
    dele = summarise_deletion(per_graph)
    dele.to_csv(sdir / "deletion_test.csv", index=False)
    print("\n=== Phép thử xoá cầu thủ (mức giảm ŷ trung bình, possession test) ===")
    show = dele[dele.method.isin(["shapley_remove", "shapley_mean", "gnnexplainer", "random", "oracle"])]
    print(show.pivot_table(index=["subset", "k", "value_fn"], columns="method", values="mean_drop")
              .to_string(float_format=lambda v: f"{v:.4f}"))

    # ---------------- D. thác nước cho possession test dẫn đến bàn thắng ----------------
    poss = pd.read_parquet(proc / "possessions.parquet")
    goals = poss[poss.has_goal.astype(bool)][["match_id", "possession"]]
    goal_keys = {(int(m), int(p)) for m, p in goals.itertuples(index=False)}
    names = display_names(events, resolve(cfg, "data.raw_dir"))
    mode = "mean" if sel.startswith("shap_mean") else "remove"
    cands = sorted(((float(v[mode][-1]), key) for key, (g, v, phi) in tables.items()
                    if key in goal_keys and 4 <= g.x.size(0) <= 9), reverse=True)[: args.n_waterfall]
    ex = []
    for y_hat, key in cands:
        g, v, phi = tables[key]
        title = (f"{g.team}, trận {key[0]}, possession {key[1]} (dẫn đến bàn thắng)\n"
                 f"Chia công theo Shapley: v(∅) = {v[mode][0]:.3f} → ŷ = {y_hat:.3f}; tổng đóng góp = {phi[mode].sum():+.3f}")
        ex.append(waterfall(g, v[mode], phi[mode], names, title, sdir / f"waterfall_{key[0]}_{key[1]}.png"))
        log.info("Hình thác nước: %s", sdir / f"waterfall_{key[0]}_{key[1]}.png")
    if ex:
        pd.concat(ex).to_csv(sdir / "waterfall_examples.csv", index=False)
    print(f"\nKết quả lưu tại {sdir}")
