"""Bước 17: hồ sơ nhiều tiêu chí của từng cách ghi công cho cầu thủ.

Tương quan với xG + xA một mình không đủ để xếp hạng các cách ghi công: xG + xA chỉ ghi nhận người sút và người chuyền
cuối, nên cách nào dồn công cho người chạm bóng cuối cũng đạt tương quan cao. Bước này đặt mọi cách ghi công lên cùng
một bộ tiêu chí, mỗi tiêu chí đo một điều khác nhau:

  1. ``rho_xg_xa``        – Spearman với xG + xA theo (trận, đội): cách chấm có nhận ra người kết thúc không?
  2. ``rho_buildup_nf``   – chỉ xét cầu thủ có xG + xA = 0 trong trận (xG + xA không xếp hạng được họ): Spearman với
                            xGBuildup theo (trận, đội). Cách chấm có phân biệt được người triển khai bóng không?
  3. ``stability``        – Spearman giữa điểm / 90 phút ở các trận lẻ và các trận chẵn (cầu thủ ≥ 4 trận).
  4. ``share_nonfinisher``– trong possession có sút: phần |điểm| chia cho những người không sút và không chuyền quyết định.
  5. ``zero_share``       – tỉ lệ cầu thủ tham gia possession nhận đúng 0 điểm.
  6. ``sum_ratio``        – tổng điểm các cầu thủ của một possession / (ŷ − v(∅)): 1 nghĩa là điểm cộng đủ thành dự đoán.
  7. ``deletion_drop``    – bỏ cầu thủ điểm cao nhất thì dự đoán của GNN giảm bao nhiêu (bước 12).

Người sút / người chuyền quyết định lấy từ sự kiện StatsBomb; các mô hình không thấy chúng (đặc trưng cắt trước cú sút).
Với mỗi cách chấm khác Shapley có kiểm định ghép cặp so với Shapley cho tiêu chí 1, 2 và 3.

Dùng: python -X utf8 scripts/17_credit_profile.py [config.yaml] [--source-config config.yaml]
Cần đã chạy bước 12, 14, 15. Đầu ra: outputs/shapley/credit_profile.csv
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve  # noqa: E402
from xai_football.credit import (KEY, paired_test, per_team_rho, split_half_stability,  # noqa: E402
                                 stability_difference)

TARGET = "xg_xa"
PKEY = ["match_id", "possession", "player_id"]


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default=None)
    ap.add_argument("--source-config", default=None)
    ap.add_argument("--arch", default="gat")
    ap.add_argument("--min-nonfinishers", type=int, default=4, help="số cầu thủ xG + xA = 0 tối thiểu của một (trận, đội)")
    return ap.parse_args()


def finishers(events: pd.DataFrame) -> pd.DataFrame:
    """(match_id, possession, player_id) của người sút cú sút đầu tiên và người chuyền quyết định của nó."""
    shots = events[(events["type"] == "Shot") & (events["team"] == events["possession_team"])].sort_values("index")
    first = shots.groupby(["match_id", "possession"]).head(1)[["match_id", "possession", "player_id", "shot_key_pass_id"]]
    passer = events[["id", "player_id"]].rename(columns={"id": "shot_key_pass_id", "player_id": "assister"})
    first = first.merge(passer, on="shot_key_pass_id", how="left")
    a = first[["match_id", "possession", "player_id"]]
    b = first[["match_id", "possession", "assister"]].rename(columns={"assister": "player_id"}).dropna()
    out = pd.concat([a, b]).dropna().drop_duplicates()
    out["player_id"] = out["player_id"].astype("int64")
    return out.assign(finisher=True)


if __name__ == "__main__":
    args = parse_args()
    cfg = load_config(args.config)
    external = args.source_config is not None
    src_cfg = load_config(args.source_config) if external else cfg
    proc, out = resolve(cfg, "data.processed_dir"), resolve(cfg, "outputs_dir")
    src_sdir = resolve(src_cfg, "outputs_dir") / "shapley"
    sdir = out / "shapley"
    sel = json.loads((src_sdir / "selection.json").read_text(encoding="utf-8"))["selected"]
    mode = "mean" if sel.startswith("shap_mean") else "remove"
    vsel = json.loads((src_sdir / "vaep_shap_selection.json").read_text(encoding="utf-8"))["selected"]

    # ---------------- khung cầu thủ-trận: bước 12 + TreeSHAP-VAEP (14) + bỏ-một-người / một mình (15) ----------------
    df = pd.read_csv(sdir / "player_match_all.csv")
    df["player_id"] = df["player_id"].astype("int64")
    v = pd.read_csv(sdir / "vaep_shap_player_match.csv")
    df = df.merge(v[KEY + ["vshap_state", "vshap_action", "vshap_action_all"]], on=KEY, how="left")
    marg = pd.read_parquet(sdir / "player_marginals.parquet")
    pm = marg.groupby(KEY)[["leave_one_out", "solo"]].sum().reset_index()
    df = df.merge(pm, on=KEY, how="left").fillna({"leave_one_out": 0.0, "solo": 0.0})
    ev_df = df if external else df[df.split == "test"]
    ev_name = "mọi trận (giải ngoài)" if external else "test"

    METHODS = {  # cột điểm xếp hạng: (nhãn, cột điểm cộng dồn dùng cho độ ổn định, có quy về 90 phút không)
        sel: ("Shapley chính xác trên GNN", sel, True),
        "leave_one_out": ("Bỏ-một-người trên GNN: v(N) − v(N∖i)", "leave_one_out", True),
        "solo": ("Một mình trên GNN: v({i}) − v(∅)", "solo", True),
        "xai_norm": ("GNNExplainer (trọng số cạnh quy về cầu thủ)", "xai_raw", True),
        vsel: ("TreeSHAP trên VAEP-lite, chia dự đoán của possession", vsel, True),
        "vshap_action": ("TreeSHAP trên VAEP-lite, cộng qua mọi hành động", "vshap_action", True),
        "vaep_contrib": ("Đóng góp VAEP-lite gốc (Σ V(a))", "vaep_contrib", True),
        "xt_contrib": ("Đóng góp xT", "xt_contrib", True),
        "xgchain": ("xGChain", "xgchain", True),
        "c_norm": ("PageRank trên mạng chuyền bóng cả trận", "c_norm", False),
    }
    METHODS = {k: v_ for k, v_ in METHODS.items() if k in df.columns and v_[1] in df.columns}

    # ---------------- điểm theo possession (tiêu chí 4, 5, 6) ----------------
    shap = pd.read_parquet(sdir / f"player_shapley_{mode}.parquet")
    base = shap[["match_id", "possession", "player_id", "split", "y", "y_hat", "v_empty", "phi"]].copy()
    base = base.merge(marg[PKEY + ["leave_one_out", "solo"]], on=PKEY, how="left")
    vp = pd.read_parquet(sdir / "vaep_shap_possession.parquet")
    base = base.merge(vp[vp.player_id > 0][PKEY + ["credit"]].rename(columns={"credit": "vshap_state"}), on=PKEY, how="left")
    edge = pd.read_parquet(out / "explanations" / f"edge_importance_{args.arch}.parquet")
    a = edge[["match_id", "possession", "src_player_id", "w_e"]].rename(columns={"src_player_id": "player_id"})
    b = edge.loc[edge.src_player_id != edge.dst_player_id, ["match_id", "possession", "dst_player_id", "w_e"]]
    node = pd.concat([a, b.rename(columns={"dst_player_id": "player_id"})]).groupby(PKEY)["w_e"].sum().rename("gnnexplainer")
    base = base.merge(node.reset_index(), on=PKEY, how="left").fillna({"vshap_state": 0.0, "gnnexplainer": 0.0})
    base = base if external else base[base.split == "test"]
    fin = finishers(pd.read_parquet(proc / "events.parquet"))
    base = base.merge(fin, on=PKEY, how="left")
    base["finisher"] = base["finisher"].fillna(False).astype(bool)
    shot = base[base.y == 1]
    shot = shot[shot.groupby(["match_id", "possession"])["finisher"].transform("any")]     # người sút phải là đỉnh của đồ thị
    POSS_COL = {sel: "phi", "leave_one_out": "leave_one_out", "solo": "solo", "xai_norm": "gnnexplainer", vsel: "vshap_state"}
    target_sum = base.drop_duplicates(["match_id", "possession"]).eval("y_hat - v_empty").sum()

    def poss_stats(col: str) -> dict:
        d = shot.assign(a=shot[col].abs())
        g = d.groupby(["match_id", "possession"])
        tot = g["a"].sum()
        nf = d[~d.finisher].groupby(["match_id", "possession"])["a"].sum().reindex(tot.index).fillna(0.0)
        ok = tot > 0
        return {"share_nonfinisher": float((nf[ok] / tot[ok]).mean()),
                "zero_share": float((base[col].abs() < 1e-12).mean()),
                "zero_share_nonfinisher": float((shot.loc[~shot.finisher, col].abs() < 1e-12).mean())}

    dele = pd.read_csv(sdir / "deletion_test.csv")
    dele = dele[(dele.subset == "mọi possession test") & (dele.k == 1) & (dele.value_fn == mode)].set_index("method")["mean_drop"]
    DELE = {sel: f"shapley_{mode}", "xai_norm": "gnnexplainer", "leave_one_out": "oracle"}

    # ---------------- bảng hồ sơ ----------------
    nf = ev_df[ev_df[TARGET] == 0]
    nf = nf[nf.groupby(["match_id", "team"])["player_id"].transform("size") >= args.min_nonfinishers]
    stab = split_half_stability(df, [m[1] for m in METHODS.values()],
                                per90={m[1] for m in METHODS.values() if m[2]}).assign(column=list(METHODS)).set_index("column")
    r1_sel, r2_sel = per_team_rho(ev_df, sel, TARGET), per_team_rho(nf, sel, "xgbuildup", min_players=args.min_nonfinishers)
    rows = []
    for c, (name, raw, p90) in METHODS.items():
        r1, r2 = per_team_rho(ev_df, c, TARGET), per_team_rho(nf, c, "xgbuildup", min_players=args.min_nonfinishers)
        row = {"method": name, "column": c, "subset": ev_name, "rho_xg_xa": float(r1.mean()), "n_team_matches": len(r1),
               "rho_buildup_nf": float(r2.mean()), "n_team_matches_nf": len(r2),
               "stability": float(stab.loc[c, "rho_split_half"]), "stability_ci_low": float(stab.loc[c, "ci_low"]),
               "stability_ci_high": float(stab.loc[c, "ci_high"])}
        if c in POSS_COL:
            row.update(poss_stats(POSS_COL[c]))
            if c != "xai_norm":                               # trọng số GNNExplainer chuẩn hoá tổng = 1, không cùng đơn vị với ŷ
                row["sum_ratio"] = float(base[POSS_COL[c]].sum() / (target_sum if c != vsel else np.nan)) if c != vsel else np.nan
        if c in DELE and DELE[c] in dele.index:
            row["deletion_drop"] = float(dele[DELE[c]])
        if c != sel:
            t1, t2 = paired_test(r1_sel, r1), paired_test(r2_sel, r2)
            sd = stability_difference(df, METHODS[sel][1], raw, True, p90)
            row.update(d_xg_xa=t1["diff_mean"], d_xg_xa_ci_low=t1["ci_low"], d_xg_xa_ci_high=t1["ci_high"], d_xg_xa_p=t1["wilcoxon_p"],
                       d_buildup=t2["diff_mean"], d_buildup_ci_low=t2["ci_low"], d_buildup_ci_high=t2["ci_high"],
                       d_buildup_p=t2["wilcoxon_p"], d_stability=sd["diff"], d_stability_ci_low=sd["ci_low"],
                       d_stability_ci_high=sd["ci_high"], d_stability_p=sd["p_boot"])
        rows.append(row)
    prof = pd.DataFrame(rows)
    prof["deletion_random"] = float(dele.get("random", np.nan))
    prof["deletion_max"] = float(dele.get("oracle", np.nan))
    prof["n_shot_possessions"] = shot.groupby(["match_id", "possession"]).ngroups
    prof["nonfinisher_share_of_participants"] = float((~shot.finisher).mean())
    prof["zero_label_share"] = float((ev_df[TARGET] == 0).mean())
    prof.to_csv(sdir / "credit_profile.csv", index=False)

    show = ["column", "rho_xg_xa", "rho_buildup_nf", "stability", "share_nonfinisher", "zero_share", "sum_ratio", "deletion_drop"]
    print(f"\n=== Hồ sơ các cách ghi công – {ev_name} ===")
    print(f"{prof.n_shot_possessions.iloc[0]} possession có sút; {prof.nonfinisher_share_of_participants.iloc[0]:.1%} cầu thủ tham gia "
          f"không sút và không chuyền quyết định; {prof.zero_label_share.iloc[0]:.1%} cầu thủ-trận có xG + xA = 0")
    print(prof[show].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\nHiệu (Shapley − cách khác), p ghép cặp:")
    print(prof[["column", "d_xg_xa", "d_xg_xa_p", "d_buildup", "d_buildup_p", "d_stability", "d_stability_ci_low",
                "d_stability_ci_high", "d_stability_p"]].iloc[1:].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print(f"\nKết quả lưu tại {sdir / 'credit_profile.csv'}")
