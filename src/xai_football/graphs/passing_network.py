"""Mạng chuyền bóng cả trận và centrality truyền thống (NetworkX).

Đỉnh = cầu thủ, cạnh có hướng passer → recipient, trọng số = số đường chuyền
thành công.  Centrality được chuẩn hoá min-max **trong nội bộ đội** theo đúng
Bước 1 của công thức Hybrid Centrality.
"""
from __future__ import annotations

import networkx as nx
import numpy as np
import pandas as pd

CENTRALITIES = ("weighted_degree", "betweenness", "pagerank", "eigenvector", "closeness")


def build_passing_network(events: pd.DataFrame, match_id: int, team: str) -> nx.DiGraph:
    df = events[(events["match_id"] == match_id) & (events["team"] == team) & (events["type"] == "Pass")
                & (events["pass_outcome"] == "Complete") & events["pass_recipient_id"].notna()
                & events["player_id"].notna()]
    G = nx.DiGraph()
    names = {}
    for r in df.itertuples(index=False):
        u, v = int(r.player_id), int(r.pass_recipient_id)
        names[u] = r.player
        names[v] = r.pass_recipient
        if G.has_edge(u, v):
            G[u][v]["weight"] += 1
        else:
            G.add_edge(u, v, weight=1)
    nx.set_node_attributes(G, names, "name")
    # vị trí trung bình khi chuyền – dùng để vẽ
    pos = df.groupby("player_id")[["x", "y"]].mean()
    nx.set_node_attributes(G, {int(k): (float(v.x), float(v.y)) for k, v in pos.iterrows()}, "pos")
    return G


def compute_centralities(G: nx.DiGraph) -> pd.DataFrame:
    if G.number_of_nodes() == 0:
        return pd.DataFrame(columns=["player_id", "player", *CENTRALITIES])
    # betweenness/closeness dùng "khoảng cách" = 1/weight (chuyền nhiều → gần nhau)
    for u, v, d in G.edges(data=True):
        d["distance"] = 1.0 / d["weight"]
    wdeg = {n: G.in_degree(n, weight="weight") + G.out_degree(n, weight="weight") for n in G.nodes}
    betw = nx.betweenness_centrality(G, weight="distance", normalized=True)
    pr = nx.pagerank(G, weight="weight")
    try:
        eig = nx.eigenvector_centrality_numpy(G.to_undirected(), weight="weight")
    except Exception:
        eig = {n: 0.0 for n in G.nodes}
    clo = nx.closeness_centrality(G, distance="distance")
    rows = [{
        "player_id": n, "player": G.nodes[n].get("name"),
        "weighted_degree": wdeg[n], "betweenness": betw[n], "pagerank": pr[n],
        "eigenvector": float(eig.get(n, 0.0)), "closeness": clo[n],
    } for n in G.nodes]
    return pd.DataFrame(rows)


def minmax(s: pd.Series) -> pd.Series:
    lo, hi = s.min(), s.max()
    if hi - lo < 1e-12:
        return pd.Series(np.zeros(len(s)), index=s.index)
    return (s - lo) / (hi - lo)


def all_team_centralities(events: pd.DataFrame) -> pd.DataFrame:
    """Centrality cho mọi (match, team) + cột *_norm chuẩn hoá nội bộ đội."""
    out = []
    pairs = events[["match_id", "team"]].dropna().drop_duplicates()
    for r in pairs.itertuples(index=False):
        G = build_passing_network(events, r.match_id, r.team)
        c = compute_centralities(G)
        c.insert(0, "team", r.team)
        c.insert(0, "match_id", r.match_id)
        out.append(c)
    df = pd.concat(out, ignore_index=True)
    for c in CENTRALITIES:
        df[f"{c}_norm"] = df.groupby(["match_id", "team"])[c].transform(minmax)
    return df
