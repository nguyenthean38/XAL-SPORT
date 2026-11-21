"""Bước 13: kiểm tra cảm quan – xếp hạng cả giải theo điểm Shapley so với Đội hình tiêu biểu UEFA EURO 2024.

Danh sách 11 cầu thủ do nhóm quan sát viên kỹ thuật của UEFA bình chọn, tra ngày 21/11/2026 tại
https://www.uefa.com/uefaeuro/history/news/028f-1b61a0e91074-427664e9bbfe-1000--uefa-euro-2024-team-of-the-tournament/
Bước này CHỈ để kiểm tra, không dùng để chỉnh phương pháp hay chọn tham số.

Điểm cả giải = tổng điểm theo trận (và điểm / 90 phút) của biến thể Shapley đã chọn trên val ở bước 12; chỉ xét cầu thủ
có ≥ 3 trận (mỗi trận ≥ 30 phút). Thứ hạng tính trong toàn bộ cầu thủ và trong nhóm vị trí (GK / DEF / MID / FWD).

Dùng: python -X utf8 scripts/13_sanity_check.py [config.yaml]
Đầu ra: outputs/shapley/season_ranking.csv, team_of_tournament_check.csv, team_of_tournament_summary.csv
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve  # noqa: E402

# (player_id của StatsBomb, tên theo UEFA, đội, tuyến theo UEFA)
TEAM_OF_TOURNAMENT = [
    (3761, "Mike Maignan", "France", "GK"),
    (3205, "Kyle Walker", "England", "DEF"),
    (17592, "William Saliba", "France", "DEF"),
    (5549, "Manuel Akanji", "Switzerland", "DEF"),
    (17620, "Marc Cucurella", "Spain", "DEF"),
    (6765, "Rodri", "Spain", "MID"),
    (16532, "Dani Olmo", "Spain", "MID"),
    (6655, "Fabián Ruiz", "Spain", "MID"),
    (316046, "Lamine Yamal", "Spain", "FWD"),
    (39565, "Jamal Musiala", "Germany", "FWD"),
    (68574, "Nico Williams", "Spain", "FWD"),
]
METHODS = {"shap": "Shapley", "xai_norm": "GNNExplainer", "xg_xa": "xG + xA", "xgchain": "xGChain",
           "xgbuildup": "xGBuildup", "vaep_contrib": "VAEP-lite", "xt_contrib": "xT", "c_norm": "PageRank"}
MIN_MATCHES = 3


def season_table(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    pos = df.groupby("player_id")["position_group"].agg(lambda s: s.mode().iloc[0])
    agg = df.groupby(["player_id", "player"]).agg(team=("team", "first"), matches=("match_id", "nunique"),
                                                   minutes=("minutes", "sum"), **{c: (c, "sum") for c in cols}).reset_index()
    agg["position_group"] = agg.player_id.map(pos)
    agg = agg[agg.matches >= MIN_MATCHES].reset_index(drop=True)
    for c in cols:
        agg[f"{c}_p90"] = agg[c] * 90.0 / agg["minutes"].clip(lower=1.0)
        agg[f"{c}_rank"] = agg[c].rank(ascending=False, method="min").astype(int)
        agg[f"{c}_rank_pos"] = agg.groupby("position_group")[c].rank(ascending=False, method="min").astype(int)
    return agg


if __name__ == "__main__":
    cfg = load_config(sys.argv[1] if len(sys.argv) > 1 else None)
    sdir = resolve(cfg, "outputs_dir") / "shapley"
    sel = json.loads((sdir / "selection.json").read_text(encoding="utf-8"))["selected"]
    df = pd.read_csv(sdir / "player_match_all.csv").rename(columns={sel: "shap"})
    cols = [c for c in METHODS if c in df.columns]
    season = season_table(df, cols).sort_values("shap", ascending=False)
    season.to_csv(sdir / "season_ranking.csv", index=False)
    n_all = len(season)
    n_pos = season.position_group.value_counts().to_dict()

    ids = [t[0] for t in TEAM_OF_TOURNAMENT]
    tott = pd.DataFrame(TEAM_OF_TOURNAMENT, columns=["player_id", "uefa_name", "uefa_team", "uefa_line"])
    tott = tott.merge(season, on="player_id", how="left")
    keep = ["uefa_name", "uefa_team", "uefa_line", "position_group", "matches", "minutes"]
    keep += [f"{c}{s}" for c in cols for s in ("", "_rank", "_rank_pos")]
    tott[keep].to_csv(sdir / "team_of_tournament_check.csv", index=False)

    # tóm tắt: bao nhiêu trong 10 cầu thủ ngoài khung thành nằm trong nhóm đầu của tuyến mình?
    field = tott[tott.uefa_line != "GK"]
    rows = []
    for c in cols:
        pct = (field[f"{c}_rank_pos"] - 1) / field.position_group.map(n_pos)        # 0 = đứng đầu tuyến
        rows.append({"method": METHODS[c], "column": c, "n_ranked": int(field[f"{c}_rank"].notna().sum()),
                     "median_rank_overall": float(field[f"{c}_rank"].median()),
                     "median_rank_in_position": float(field[f"{c}_rank_pos"].median()),
                     "n_in_top10pct_of_position": int((pct < 0.10).sum()),
                     "n_in_top25pct_of_position": int((pct < 0.25).sum()),
                     "mean_percentile_in_position": float(1 - pct.mean())})
    summ = pd.DataFrame(rows)
    summ.to_csv(sdir / "team_of_tournament_summary.csv", index=False)

    print(f"Biến thể Shapley: {sel}. Cầu thủ ≥ {MIN_MATCHES} trận: {n_all} (theo tuyến: {n_pos})")
    print("\nTop 15 cả giải theo tổng điểm Shapley:")
    print(season[["player", "team", "position_group", "matches", "minutes", "shap", "shap_p90", "xg_xa"]].head(15)
          .to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print("\nĐội hình tiêu biểu UEFA EURO 2024 – thứ hạng (toàn giải / trong tuyến):")
    show = tott[["uefa_name", "position_group", "matches", "shap", "shap_rank", "shap_rank_pos", "xai_norm_rank",
                 "xai_norm_rank_pos", "xg_xa_rank", "xg_xa_rank_pos", "xgchain_rank_pos", "xgbuildup_rank_pos"]]
    print(show.to_string(index=False, float_format=lambda v: f"{v:.2f}"))
    print("\nTóm tắt cho 10 cầu thủ ngoài khung thành:")
    print(summ.drop(columns="column").to_string(index=False, float_format=lambda v: f"{v:.2f}"))
