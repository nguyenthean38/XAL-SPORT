"""Bước 4: mạng chuyền bóng cả trận + centrality truyền thống.

Đây là **Bước 1** của công thức Hybrid Centrality: C_norm(p) = centrality truyền
thống của cầu thủ p, chuẩn hoá min-max trong nội bộ đội.  Script này:
  * dựng mạng chuyền bóng (đỉnh = cầu thủ, cạnh = đường chuyền thành công) cho
    mọi (trận, đội) và tính 5 centrality (weighted degree, betweenness, PageRank,
    eigenvector, closeness);
  * thống kê cấu trúc mạng;
  * đối chiếu từng centrality với hai mốc định lượng: xG + xA (nhãn khách quan
    dùng tối ưu α) và đóng góp xT (baseline tuần trước) bằng Spearman theo
    (trận, đội) → chọn centrality cho Bước 1;
  * phân tích centrality theo nhóm vị trí (GK/DEF/MID/FWD);
  * vẽ mạng chuyền bóng của một trận minh hoạ.
Kết quả lưu vào outputs/centrality_*.csv, outputs/passing_network_*.png.
"""
import json
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve  # noqa: E402
from xai_football.data.extract import load_lineups  # noqa: E402
from xai_football.data.possessions import player_roster  # noqa: E402
from xai_football.graphs.passing_network import (  # noqa: E402
    CENTRALITIES, all_team_centralities, build_passing_network, compute_centralities, minmax)

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

LABELS = {"weighted_degree": "Weighted degree", "betweenness": "Betweenness", "pagerank": "PageRank",
          "eigenvector": "Eigenvector", "closeness": "Closeness"}


def network_stats(events: pd.DataFrame) -> pd.DataFrame:
    import networkx as nx

    rows = []
    for r in events[["match_id", "team"]].dropna().drop_duplicates().itertuples(index=False):
        G = build_passing_network(events, r.match_id, r.team)
        n, m = G.number_of_nodes(), G.number_of_edges()
        w = np.array([d["weight"] for _, _, d in G.edges(data=True)])
        rows.append({
            "match_id": r.match_id, "team": r.team, "n_players": n, "n_edges": m,
            "n_passes": int(w.sum()) if len(w) else 0,
            "density": nx.density(G) if n > 1 else 0.0,
            "reciprocity": nx.reciprocity(G) if m else 0.0,
            "mean_edge_weight": float(w.mean()) if len(w) else 0.0,
            "max_edge_weight": int(w.max()) if len(w) else 0,
        })
    return pd.DataFrame(rows)


def mean_spearman(df: pd.DataFrame, a: str, b: str, min_players: int = 5) -> tuple[float, float, int, float]:
    """Spearman(a, b) tính riêng từng (trận, đội) rồi lấy trung bình. Trả (mean, std, n, tỉ lệ dương)."""
    rho = []
    for _, g in df.groupby(["match_id", "team"]):
        g = g[[a, b]].dropna()
        if len(g) >= min_players and g[a].std() > 0 and g[b].std() > 0:
            rho.append(spearmanr(g[a], g[b]).correlation)
    rho = np.array(rho, dtype=float)
    return float(np.nanmean(rho)), float(np.nanstd(rho)), len(rho), float((rho > 0).mean())


def plot_network(events: pd.DataFrame, match_id: int, team: str, centrality: str, title: str, path: Path,
                 nicknames: dict | None = None, min_node_passes: int = 15) -> None:
    """Vẽ mạng; ẩn cầu thủ có tổng số đường chuyền (đi + đến) < ``min_node_passes`` (dự bị vào sân muộn)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    G = build_passing_network(events, match_id, team)
    cent = compute_centralities(G).set_index("player_id")
    cent["norm"] = minmax(cent[centrality])
    deg = {n: G.in_degree(n, weight="weight") + G.out_degree(n, weight="weight") for n in G.nodes}
    pos = {n: (p[0] * 120, p[1] * 80) for n, p in G.nodes(data="pos") if p is not None and deg[n] >= min_node_passes}

    fig, ax = plt.subplots(figsize=(10, 6.8))
    # sân
    ax.plot([0, 120, 120, 0, 0], [0, 0, 80, 80, 0], color="black", lw=1)
    ax.plot([60, 60], [0, 80], color="black", lw=1)
    ax.add_patch(plt.Circle((60, 40), 10, fill=False, color="black", lw=1))
    for x0, s in ((0, 1), (120, -1)):
        ax.plot([x0, x0 + s * 18, x0 + s * 18, x0], [18, 18, 62, 62], color="black", lw=1)
        ax.plot([x0, x0 + s * 6, x0 + s * 6, x0], [30, 30, 50, 50], color="black", lw=1)
    # cạnh
    wmax = max(d["weight"] for _, _, d in G.edges(data=True))
    for u, v, d in G.edges(data=True):
        if u not in pos or v not in pos or d["weight"] < 3:
            continue
        (x1, y1), (x2, y2) = pos[u], pos[v]
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="-|>", color="tab:blue", alpha=0.25 + 0.6 * d["weight"] / wmax,
                                    lw=0.5 + 4 * d["weight"] / wmax, shrinkA=10, shrinkB=10))
    # đỉnh
    for n, (x, y) in pos.items():
        c = cent.loc[n, "norm"] if n in cent.index else 0.0
        ax.scatter(x, y, s=250 + 1400 * c, color=plt.cm.Reds(0.3 + 0.7 * c), edgecolor="black", zorder=3)
        full = str(G.nodes[n].get("name") or n)
        name = (nicknames or {}).get(n) or full.split()[-1]
        ax.text(x, y - 4.2, name, ha="center", va="top", fontsize=8, zorder=4)
    ax.set_xlim(-3, 123)
    ax.set_ylim(-3, 83)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(f"{title}\nĐỉnh: vị trí trung bình khi chuyền, kích thước/màu = {LABELS[centrality]} "
                 f"(chuẩn hoá nội bộ đội); cạnh: ≥ 3 đường chuyền thành công; ẩn cầu thủ < {min_node_passes} đường chuyền", fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    cfg = load_config(sys.argv[1] if len(sys.argv) > 1 else None)
    proc, out, raw = resolve(cfg, "data.processed_dir"), resolve(cfg, "outputs_dir"), resolve(cfg, "data.raw_dir")
    events = pd.read_parquet(proc / "events.parquet")
    split = json.load(open(proc / "split.json", encoding="utf-8"))
    chosen = cfg["hybrid"]["centrality"]

    # --- 1. Thống kê mạng ---
    stats = network_stats(events)
    stats.to_csv(out / "passing_network_stats.csv", index=False)
    print("=== Mạng chuyền bóng cả trận (mỗi dòng = 1 đội trong 1 trận) ===")
    print(f"Số mạng: {len(stats)}")
    print(stats[["n_players", "n_edges", "n_passes", "density", "reciprocity", "mean_edge_weight", "max_edge_weight"]]
          .describe().loc[["mean", "std", "min", "max"]].to_string(float_format=lambda v: f"{v:.3f}"))

    # --- 2. Centrality cho mọi (trận, đội) ---
    cent = all_team_centralities(events)
    xt = pd.read_csv(out / "xt_player_match.csv")[["match_id", "team", "player_id", "xt_contrib", "xg", "xa", "xg_xa"]]
    cent = cent.merge(xt, on=["match_id", "team", "player_id"], how="left")
    cent[["xt_contrib", "xg", "xa", "xg_xa"]] = cent[["xt_contrib", "xg", "xa", "xg_xa"]].fillna(0.0)
    roster = player_roster(events)[["match_id", "team", "player_id", "position", "position_group"]]
    cent = cent.merge(roster, on=["match_id", "team", "player_id"], how="left")
    cent["split"] = cent["match_id"].map({m: s for s, ids in split.items() for m in ids})
    cent.to_csv(out / "centrality_player_match.csv", index=False)
    print(f"\nSố dòng (cầu thủ-trận): {len(cent)}")

    # --- 3. Đối chiếu centrality với xG+xA và xT ---
    rows = []
    for c in CENTRALITIES:
        m1, s1, n1, p1 = mean_spearman(cent, c, "xg_xa")
        m2, s2, n2, p2 = mean_spearman(cent, c, "xt_contrib")
        rows.append({"centrality": c, "rho_xg_xa": m1, "std_xg_xa": s1, "pos_frac_xg_xa": p1,
                     "rho_xt": m2, "std_xt": s2, "pos_frac_xt": p2, "n_team_matches": n1})
    corr = pd.DataFrame(rows)
    corr.to_csv(out / "centrality_correlation.csv", index=False)
    print("\n=== Spearman trung bình theo (trận, đội) giữa centrality và mốc định lượng ===")
    print(corr.to_string(index=False, float_format=lambda v: f"{v:.3f}"))

    # tương quan giữa các centrality với nhau (mức dư thừa)
    inter = pd.DataFrame(index=list(CENTRALITIES), columns=list(CENTRALITIES), dtype=float)
    for a in CENTRALITIES:
        for b in CENTRALITIES:
            inter.loc[a, b] = 1.0 if a == b else mean_spearman(cent, a, b)[0]
    inter.to_csv(out / "centrality_intercorrelation.csv")
    print("\n=== Spearman trung bình giữa các centrality ===")
    print(inter.to_string(float_format=lambda v: f"{v:.2f}"))

    # --- 4. Centrality theo nhóm vị trí ---
    bypos = cent.groupby("position_group")[[f"{c}_norm" for c in CENTRALITIES] + ["xg_xa", "xt_contrib"]].mean()
    bypos["n"] = cent.groupby("position_group").size()
    bypos = bypos.reindex(["GK", "DEF", "MID", "FWD"])
    bypos.to_csv(out / "centrality_by_position.csv")
    print("\n=== Trung bình centrality chuẩn hoá & mốc định lượng theo nhóm vị trí ===")
    print(bypos.to_string(float_format=lambda v: f"{v:.3f}"))

    # --- 5. Tổng hợp cả giải cho centrality đã chọn ---
    agg = {"matches": ("match_id", "nunique"), "cent_norm_mean": (f"{chosen}_norm", "mean"),
           "xt_total": ("xt_contrib", "sum"), "xg_xa_total": ("xg_xa", "sum")}
    season = cent.groupby(["player_id", "player"]).agg(**agg).reset_index()
    season = season[season["matches"] >= 3].sort_values("cent_norm_mean", ascending=False)
    season.to_csv(out / "centrality_player_season.csv", index=False)
    print(f"\nTop 10 cầu thủ theo {LABELS[chosen]} chuẩn hoá trung bình (≥ 3 trận):")
    print(season.head(10).to_string(index=False, float_format=lambda v: f"{v:.3f}"))

    # --- 6. Vẽ mạng minh hoạ: trận chung kết ---
    matches = pd.read_parquet(raw / "matches.parquet")
    lu = load_lineups(raw)
    nick = {int(r.player_id): (r.nickname if isinstance(r.nickname, str) and r.nickname else r.player.split()[-1])
            for r in lu.drop_duplicates("player_id").itertuples(index=False)}
    final = matches[matches["competition_stage"] == "Final"]
    row = final.iloc[0] if len(final) else matches.iloc[-1]
    for team in (row["home_team"], row["away_team"]):
        title = (f"Mạng chuyền bóng – {team} | {row['home_team']} {row['home_score']}–{row['away_score']} "
                 f"{row['away_team']} ({row['competition_stage']}, {row['match_date']})")
        p = out / f"passing_network_{row['match_id']}_{team.replace(' ', '_')}.png"
        plot_network(events, int(row["match_id"]), team, chosen, title, p, nicknames=nick)
        print(f"Đã vẽ {p}")
    print(f"\nKết quả lưu tại {out}")
