"""Bước 13: kiểm tra cảm quan – xếp hạng cả giải theo điểm Shapley so với một danh sách tham chiếu do tổ chức giải công bố.

  * UEFA Euro 2024: Đội hình tiêu biểu, 11 cầu thủ do nhóm quan sát viên kỹ thuật của UEFA bình chọn, tra ngày 21/11/2026 tại
    https://www.uefa.com/uefaeuro/history/news/028f-1b61a0e91074-427664e9bbfe-1000--uefa-euro-2024-team-of-the-tournament/
  * FIFA World Cup 2022: FIFA không công bố đội hình tiêu biểu cho giải này, nên dùng 6 cầu thủ nhận giải thưởng cá nhân
    chính thức (Quả bóng Vàng / Bạc / Đồng, Chiếc giày Vàng / Bạc / Đồng, Găng tay Vàng, Cầu thủ trẻ), tra ngày 26/11/2026 tại
    https://www.plus.fifa.com/en/showcase/awarded-players-2022-fifa-world-cup/d2fce775-eea1-418e-8582-4c94254a13f3
Bước này CHỈ để kiểm tra, không dùng để chỉnh phương pháp hay chọn tham số.

Điểm cả giải = tổng điểm theo trận (và điểm / 90 phút) của biến thể Shapley đã chọn trên val ở bước 12; chỉ xét cầu thủ
có ≥ 3 trận (mỗi trận ≥ 30 phút). Thứ hạng tính trong toàn bộ cầu thủ và trong nhóm vị trí (GK / DEF / MID / FWD).

Dùng: python -X utf8 scripts/13_sanity_check.py [config.yaml]
      python -X utf8 scripts/13_sanity_check.py config_wc2022.yaml --source-config config.yaml
Đầu ra (trong outputs/.../shapley/): season_ranking.csv và
      Euro 2024      : team_of_tournament_check.csv, team_of_tournament_summary.csv
      World Cup 2022 : awards_check.csv, awards_summary.csv
"""
import argparse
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
# (player_id của StatsBomb, tên, đội, tuyến, giải thưởng) – giải thưởng cá nhân chính thức của FIFA World Cup 2022
WORLD_CUP_2022_AWARDS = [
    (6909, "Emiliano Martínez", "Argentina", "GK", "Găng tay Vàng"),
    (5503, "Lionel Messi", "Argentina", "FWD", "Quả bóng Vàng, Chiếc giày Bạc"),
    (3009, "Kylian Mbappé", "France", "FWD", "Quả bóng Bạc, Chiếc giày Vàng"),
    (5463, "Luka Modrić", "Croatia", "MID", "Quả bóng Đồng"),
    (3604, "Olivier Giroud", "France", "FWD", "Chiếc giày Đồng"),
    (38718, "Enzo Fernández", "Argentina", "MID", "Cầu thủ trẻ xuất sắc nhất"),
]
# competition_id của StatsBomb → (tên danh sách, tiền tố cột, tiền tố file, danh sách có thêm cột giải thưởng)
REFERENCES = {
    55: ("Đội hình tiêu biểu UEFA EURO 2024", "uefa", "team_of_tournament", [(*t, "") for t in TEAM_OF_TOURNAMENT]),
    43: ("Giải thưởng cá nhân FIFA World Cup 2022", "ref", "awards", WORLD_CUP_2022_AWARDS),
}
METHODS = {"shap": "Shapley", "xai_norm": "GNNExplainer", "xg_xa": "xG + xA", "xgchain": "xGChain",
           "xgbuildup": "xGBuildup", "vaep_contrib": "VAEP-lite", "xt_contrib": "xT", "c_norm": "PageRank"}
MIN_MATCHES = 3


def season_table(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    pos = df.groupby("player_id")["position_group"].agg(lambda s: s.mode().iloc[0])
    # Gộp theo player_id, KHÔNG theo tên: StatsBomb có thể ghi một cầu thủ bằng hai tên ở hai trận (World Cup 2022:
    # "Phil Foden" / "Philip Foden"); gộp theo (id, tên) sẽ tách người đó làm hai và loại khỏi nhóm ≥ 3 trận.
    name = df.groupby("player_id")["player"].first()
    agg = df.groupby("player_id").agg(team=("team", "first"), matches=("match_id", "nunique"),
                                      minutes=("minutes", "sum"), **{c: (c, "sum") for c in cols}).reset_index()
    agg.insert(1, "player", agg["player_id"].map(name))
    agg["position_group"] = agg.player_id.map(pos)
    agg = agg[agg.matches >= MIN_MATCHES].reset_index(drop=True)
    for c in cols:
        agg[f"{c}_p90"] = agg[c] * 90.0 / agg["minutes"].clip(lower=1.0)
        agg[f"{c}_rank"] = agg[c].rank(ascending=False, method="min").astype(int)
        agg[f"{c}_rank_pos"] = agg.groupby("position_group")[c].rank(ascending=False, method="min").astype(int)
    return agg


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default=None)
    ap.add_argument("--source-config", default=None, help="config của giải nguồn (nơi biến thể Shapley được chọn trên val)")
    args = ap.parse_args()
    cfg = load_config(args.config)
    src_cfg = load_config(args.source_config) if args.source_config else cfg
    sdir = resolve(cfg, "outputs_dir") / "shapley"
    sel = json.loads((resolve(src_cfg, "outputs_dir") / "shapley" / "selection.json").read_text(encoding="utf-8"))["selected"]
    label, pre, stem, ref_list = REFERENCES[int(cfg["data"]["competitions"][0]["competition_id"])]
    df = pd.read_csv(sdir / "player_match_all.csv").rename(columns={sel: "shap"})
    # Điểm cả giải là TỔNG qua các trận nên phải cộng điểm gốc. xai_norm đã chuẩn hoá min-max trong từng (trận, đội)
    # (cầu thủ thấp nhất đội luôn = 0), cộng nó qua các trận không còn là tổng đóng góp → dùng xai_raw.
    if "xai_raw" in df.columns:
        df["xai_norm"] = df["xai_raw"]
    cols = [c for c in METHODS if c in df.columns]
    season = season_table(df, cols).sort_values("shap", ascending=False)
    season.to_csv(sdir / "season_ranking.csv", index=False)
    n_all = len(season)
    n_pos = season.position_group.value_counts().to_dict()

    tott = pd.DataFrame(ref_list, columns=["player_id", f"{pre}_name", f"{pre}_team", f"{pre}_line", "award"])
    tott = tott.merge(season, on="player_id", how="left")
    keep = [f"{pre}_name", f"{pre}_team", f"{pre}_line"] + (["award"] if tott.award.str.len().any() else [])
    keep += ["position_group", "matches", "minutes"]
    keep += [f"{c}{s}" for c in cols for s in ("", "_rank", "_rank_pos")]
    tott[keep].to_csv(sdir / f"{stem}_check.csv", index=False)

    # tóm tắt: bao nhiêu cầu thủ ngoài khung thành của danh sách nằm trong nhóm đầu của tuyến mình?
    field = tott[tott[f"{pre}_line"] != "GK"]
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
    summ.to_csv(sdir / f"{stem}_summary.csv", index=False)

    print(f"Biến thể Shapley: {sel}. Cầu thủ ≥ {MIN_MATCHES} trận: {n_all} (theo tuyến: {n_pos})")
    print("\nTop 15 cả giải theo tổng điểm Shapley:")
    print(season[["player", "team", "position_group", "matches", "minutes", "shap", "shap_p90", "xg_xa"]].head(15)
          .to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(f"\n{label} – thứ hạng (toàn giải / trong tuyến):")
    show = tott[[f"{pre}_name", "position_group", "matches", "shap", "shap_rank", "shap_rank_pos", "xai_norm_rank",
                 "xai_norm_rank_pos", "xg_xa_rank", "xg_xa_rank_pos", "xgchain_rank_pos", "xgbuildup_rank_pos"]]
    print(show.to_string(index=False, float_format=lambda v: f"{v:.2f}"))
    print(f"\nTóm tắt cho {len(field)} cầu thủ ngoài khung thành:")
    print(summ.drop(columns="column").to_string(index=False, float_format=lambda v: f"{v:.2f}"))
