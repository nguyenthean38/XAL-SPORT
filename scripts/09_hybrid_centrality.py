"""Bước 9: Hybrid Centrality – ghép centrality truyền thống (Bước 1) với điểm XAI (Bước 2), chọn α (Bước 3).

Đầu vào: outputs/centrality_player_match.csv (Bước 4), outputs/explanations/edge_importance_{arch}.parquet (Bước 8),
         outputs/xt_player_match.csv, outputs/vaep_player_match.csv, data/processed/events.parquet (số phút).
Đầu ra : outputs/hc_alpha_search.csv, hc_alpha_curve.png, hc_player_match.csv, hc_comparison.csv,
         hc_player_season.csv, hc_by_position.csv, hc_ablation.csv.

α được chọn HOÀN TOÀN trên tập validation (grid 0…1, bước cfg.hybrid.alpha_grid_step) theo Spearman với
nhãn định lượng cfg.hybrid.ground_truth (mặc định xG + xA); tập test chỉ dùng để báo cáo.
Dùng: python -X utf8 scripts/09_hybrid_centrality.py [config.yaml] [--arch gat]
"""
import argparse
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr, wilcoxon

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve, set_seed  # noqa: E402
from xai_football.data.possessions import player_match_minutes  # noqa: E402
from xai_football.hybrid import alpha_search, assemble, hybrid_centrality, mean_spearman, xai_scores  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("hybrid")

LABELS = {"pagerank_norm": "PageRank", "betweenness_norm": "Betweenness", "closeness_norm": "Closeness",
          "weighted_degree_norm": "Weighted degree", "eigenvector_norm": "Eigenvector"}


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default=None)
    ap.add_argument("--arch", default="gat", choices=["gat", "gcn"])
    return ap.parse_args()


def per_team_rho(df: pd.DataFrame, a: str, b: str, min_players: int = 5) -> pd.Series:
    """Spearman(a, b) cho từng (trận, đội) – để kiểm định ghép cặp."""
    out = {}
    for key, g in df.groupby(["match_id", "team"]):
        g = g[[a, b]].dropna()
        if len(g) >= min_players and g[a].std() > 0 and g[b].std() > 0:
            out[key] = spearmanr(g[a], g[b]).correlation
    return pd.Series(out)


def paired_test(r1: pd.Series, r2: pd.Series, n_boot: int = 2000, seed: int = 42) -> dict:
    """So sánh ghép cặp hai dãy Spearman theo (trận, đội): hiệu trung bình, CI bootstrap 95%, Wilcoxon p."""
    idx = r1.index.intersection(r2.index)
    d = (r1.loc[idx] - r2.loc[idx]).to_numpy()
    rng = np.random.default_rng(seed)
    boots = np.array([rng.choice(d, size=len(d), replace=True).mean() for _ in range(n_boot)])
    try:
        p = float(wilcoxon(d).pvalue) if np.any(d != 0) else 1.0
    except ValueError:
        p = float("nan")
    return {"diff_mean": float(d.mean()), "ci_low": float(np.percentile(boots, 2.5)),
            "ci_high": float(np.percentile(boots, 97.5)), "wilcoxon_p": p, "n_pairs": int(len(d)),
            "frac_improved": float((d > 0).mean())}


def build_table(cfg, out, arch, c_col, events, cent, vaep, log_prefix=""):
    """Ghép dữ liệu, chọn α trên val, trả về (df đầy đủ, α*, bảng α, bảng so sánh test)."""
    hcfg = cfg["hybrid"]
    target = {"xg_xa": "xg_xa", "xt": "xt_contrib", "vaep_lite": "vaep_contrib"}[hcfg.get("ground_truth", "xg_xa")]
    edge = pd.read_parquet(out / "explanations" / f"edge_importance_{arch}.parquet")
    xai = xai_scores(edge)
    minutes = player_match_minutes(events)
    df = assemble(cent, xai, minutes, c_col=c_col, min_minutes=float(hcfg.get("min_minutes_player", 0)))
    df = df.merge(vaep[["match_id", "team", "player_id", "vaep_contrib"]], on=["match_id", "team", "player_id"], how="left")
    df["vaep_contrib"] = df["vaep_contrib"].fillna(0.0)
    # --- đối chứng cho thành phần XAI: explainer có thực sự đóng góp? ---
    # (a) mask ĐỀU: w_e = 1/E – chỉ còn thông tin "tham gia possession có ŷ cao"
    uni = edge.copy()
    uni["w_e"] = 1.0 / uni.groupby(["match_id", "possession"])["w_e"].transform("size")
    xai_uni = xai_scores(uni).rename(columns={"xai_raw": "xai_uniform_raw"})[["match_id", "team", "player_id", "xai_uniform_raw"]]
    # (b) tổng ŷ_s của các possession cầu thủ tham gia (không có trọng số cạnh)
    part = pd.concat([edge[["match_id", "possession", "team", "src_player_id", "y_hat"]].rename(columns={"src_player_id": "player_id"}),
                      edge[["match_id", "possession", "team", "dst_player_id", "y_hat"]].rename(columns={"dst_player_id": "player_id"})])
    part = part.drop_duplicates(["match_id", "possession", "team", "player_id"])
    inv = part.groupby(["match_id", "team", "player_id"])["y_hat"].sum().rename("involvement_raw").reset_index()
    for extra_df in (xai_uni, inv):
        extra_df["player_id"] = extra_df["player_id"].astype("int64")
        df = df.merge(extra_df, on=["match_id", "team", "player_id"], how="left")
    df["xai_uniform_raw"] = df["xai_uniform_raw"].fillna(0.0)
    df["involvement_raw"] = df["involvement_raw"].fillna(0.0)
    from xai_football.graphs.passing_network import minmax
    df["xai_uniform_norm"] = df.groupby(["match_id", "team"])["xai_uniform_raw"].transform(minmax)
    df["involvement_norm"] = df.groupby(["match_id", "team"])["involvement_raw"].transform(minmax)
    # thêm các centrality khác (đã chuẩn hoá) để so sánh
    extra = [c for c in LABELS if c != c_col and c in cent.columns]
    df = df.merge(cent[["match_id", "team", "player_id", *extra]].assign(player_id=lambda d: d.player_id.astype("int64")),
                  on=["match_id", "team", "player_id"], how="left")

    val = df[df["split"] == "val"]
    alpha_star, table = alpha_search(val, target=target, step=float(hcfg.get("alpha_grid_step", 0.05)))
    df["hc"] = hybrid_centrality(df["c_norm"], df["xai_norm"], alpha_star)
    log.info("%sα* = %.2f (val ρ = %.3f)", log_prefix, alpha_star, table.loc[table.alpha == alpha_star, "rho_val_mean"].iloc[0])

    test = df[df["split"] == "test"]
    cands = [("Hybrid Centrality (α*)", "hc"), (f"{LABELS[c_col]} thuần (α = 1)", "c_norm"),
             ("XAI thuần (α = 0)", "xai_norm"),
             ("Đối chứng: XAI với mask đều (không dùng explainer)", "xai_uniform_norm"),
             ("Đối chứng: Σ ŷ possession tham gia", "involvement_norm"),
             ("Đóng góp xT", "xt_contrib"), ("Đóng góp VAEP-lite", "vaep_contrib")]
    cands += [(f"{LABELS[c]} thuần", c) for c in extra]
    rows = []
    rho_hc = per_team_rho(test, "hc", target)
    for name, col in cands:
        if col == target:
            continue
        m, s, n = mean_spearman(test, col, target)
        m_all, _, n_all = mean_spearman(df, col, target)
        row = {"method": name, "column": col, "rho_test_mean": m, "rho_test_std": s, "n_test": n,
               "rho_all_mean": m_all, "n_all": n_all}
        if col != "hc":
            row.update({f"vs_hc_{k}": v for k, v in paired_test(rho_hc, per_team_rho(test, col, target)).items()})
        rows.append(row)
    comp = pd.DataFrame(rows)
    return df, alpha_star, table, comp, target


if __name__ == "__main__":
    args = parse_args()
    cfg = load_config(args.config)
    set_seed(cfg["seed"])
    proc, out = resolve(cfg, "data.processed_dir"), resolve(cfg, "outputs_dir")
    hcfg = cfg["hybrid"]
    c_main = f"{hcfg['centrality']}_norm"

    events = pd.read_parquet(proc / "events.parquet")
    cent = pd.read_csv(out / "centrality_player_match.csv")
    vaep = pd.read_csv(out / "vaep_player_match.csv")

    # ---------------- chính: centrality cấu hình + arch chọn ----------------
    df, alpha_star, table, comp, target = build_table(cfg, out, args.arch, c_main, events, cent, vaep)
    table.to_csv(out / "hc_alpha_search.csv", index=False)
    df.to_csv(out / "hc_player_match.csv", index=False)
    comp.to_csv(out / "hc_comparison.csv", index=False)

    print(f"\n=== Hybrid Centrality ({LABELS[c_main]} + XAI từ {args.arch.upper()}), nhãn = {target}, "
          f"lọc ≥ {hcfg.get('min_minutes_player', 0)} phút ===")
    print(f"α* = {alpha_star:.2f} chọn trên val; số cầu thủ-trận sau lọc: {len(df)} "
          f"(train {sum(df.split == 'train')}, val {sum(df.split == 'val')}, test {sum(df.split == 'test')})")
    print("\nGrid α (val):")
    print(table.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print("\nSo sánh trên test (Spearman với nhãn, trung bình theo (trận, đội); vs_hc_* = kiểm định ghép cặp so với HC):")
    print(comp.to_string(index=False, float_format=lambda v: f"{v:.3f}"))

    # α* theo từng nhãn định lượng (phân tích phụ: centrality có hữu ích với nhãn khác không?)
    rows = []
    for tgt, nm in (("xg_xa", "xG + xA"), ("vaep_contrib", "đóng góp VAEP-lite"), ("xt_contrib", "đóng góp xT")):
        a_, t_ = alpha_search(df[df.split == "val"], target=tgt, step=float(hcfg.get("alpha_grid_step", 0.05)))
        te = df[df.split == "test"]
        rows.append({"target": nm, "alpha_star": a_, "rho_val_hc": float(t_.loc[t_.alpha == a_, "rho_val_mean"].iloc[0]),
                     "rho_val_alpha1": float(t_.loc[t_.alpha == 1.0, "rho_val_mean"].iloc[0]),
                     "rho_val_alpha0": float(t_.loc[t_.alpha == 0.0, "rho_val_mean"].iloc[0]),
                     "rho_test_hc": mean_spearman(te.assign(hc=hybrid_centrality(te.c_norm, te.xai_norm, a_)), "hc", tgt)[0],
                     "rho_test_alpha1": mean_spearman(te, "c_norm", tgt)[0], "rho_test_alpha0": mean_spearman(te, "xai_norm", tgt)[0]})
    by_target = pd.DataFrame(rows)
    by_target.to_csv(out / "hc_alpha_by_target.csv", index=False)
    print("\nα* theo nhãn định lượng (val) và kết quả test tương ứng:")
    print(by_target.to_string(index=False, float_format=lambda v: f"{v:.3f}"))

    # đường cong α
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(table.alpha, table.rho_val_mean, marker="o", label="val")
    test_curve = [mean_spearman(df[df.split == "test"].assign(hc=hybrid_centrality(df[df.split == "test"].c_norm,
                  df[df.split == "test"].xai_norm, a)), "hc", target)[0] for a in table.alpha]
    ax.plot(table.alpha, test_curve, marker="s", ls="--", label="test (chỉ để tham khảo)")
    ax.axvline(alpha_star, color="gray", ls=":", label=f"α* = {alpha_star:.2f}")
    ax.set_xlabel("α (trọng số centrality truyền thống)"); ax.set_ylabel(f"Spearman(K_α, {target}) trung bình")
    ax.set_title(f"Điểm kết hợp K_α = α·{LABELS[c_main]} + (1−α)·điểm GNNExplainer ({args.arch.upper()})")
    ax.legend(); ax.grid(alpha=0.3); fig.tight_layout(); fig.savefig(out / "hc_alpha_curve.png", dpi=150); plt.close(fig)

    # theo nhóm vị trí (toàn bộ)
    bypos = df.groupby("position_group")[["c_norm", "xai_norm", "hc", "xg_xa", "xt_contrib"]].mean()
    bypos["n"] = df.groupby("position_group").size()
    bypos = bypos.reindex(["GK", "DEF", "MID", "FWD"])
    bypos.to_csv(out / "hc_by_position.csv")
    print("\nTrung bình theo nhóm vị trí (sau lọc phút):")
    print(bypos.to_string(float_format=lambda v: f"{v:.3f}"))

    # xếp hạng cả giải
    season = (df.groupby(["player_id", "player"]).agg(matches=("match_id", "nunique"), hc_mean=("hc", "mean"),
              c_norm_mean=("c_norm", "mean"), xai_norm_mean=("xai_norm", "mean"),
              xg_xa_total=("xg_xa", "sum"), xt_total=("xt_contrib", "sum")).reset_index())
    season = season[season.matches >= 3].sort_values("hc_mean", ascending=False)
    season.to_csv(out / "hc_player_season.csv", index=False)
    print("\nTop 10 cầu thủ theo HC trung bình (≥ 3 trận):")
    print(season.head(10).to_string(index=False, float_format=lambda v: f"{v:.3f}"))

    # sanity check định tính: trận chung kết (3943043 Euro) – đội vô địch
    matches = pd.read_parquet(resolve(cfg, "data.raw_dir") / "matches.parquet")
    final = matches[matches["competition_stage"] == "Final"]
    if len(final):
        mid = int(final.iloc[0]["match_id"])
        winner = final.iloc[0]["home_team"] if final.iloc[0]["home_score"] >= final.iloc[0]["away_score"] else final.iloc[0]["away_team"]
        sub = df[(df.match_id == mid) & (df.team == winner)].sort_values("hc", ascending=False)
        print(f"\nTrận chung kết – {winner}: top 5 theo HC")
        print(sub[["player", "position_group", "minutes", "c_norm", "xai_norm", "hc", "xg_xa"]].head(5)
              .to_string(index=False, float_format=lambda v: f"{v:.2f}"))

    # ---------------- ablation: centrality khác / arch khác ----------------
    abl = []
    variants = [(c_main, args.arch)]
    for c in ("betweenness_norm", "closeness_norm"):
        if c != c_main and c in cent.columns:
            variants.append((c, args.arch))
    other = "gcn" if args.arch == "gat" else "gat"
    if (out / "explanations" / f"edge_importance_{other}.parquet").exists():
        variants.append((c_main, other))
    for c_col, arch in variants:
        d_, a_, t_, comp_, _ = build_table(cfg, out, arch, c_col, events, cent, vaep, log_prefix=f"[ablation {c_col}/{arch}] ")
        hc_row = comp_[comp_.column == "hc"].iloc[0]
        c_row = comp_[comp_.column == "c_norm"].iloc[0]
        x_row = comp_[comp_.column == "xai_norm"].iloc[0]
        abl.append({"centrality": LABELS[c_col], "explainer_model": arch, "alpha_star": a_,
                    "rho_val_hc": float(t_.loc[t_.alpha == a_, "rho_val_mean"].iloc[0]),
                    "rho_test_hc": hc_row.rho_test_mean, "rho_test_centrality": c_row.rho_test_mean,
                    "rho_test_xai": x_row.rho_test_mean, "hc_vs_centrality_diff": c_row.vs_hc_diff_mean,
                    "hc_vs_centrality_p": c_row.vs_hc_wilcoxon_p})
    abl = pd.DataFrame(abl)
    abl.to_csv(out / "hc_ablation.csv", index=False)
    print("\nAblation (test):")
    print(abl.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(f"\nKết quả lưu tại {out} (hc_*.csv, hc_alpha_curve.png)")
