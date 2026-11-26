"""Gom số liệu cho bộ slide Shapley (scripts/slides/build_slides_shapley.js) vào một file JSON, đọc thẳng từ outputs/.

Dùng: python -X utf8 scripts/slides/slide_facts.py   →  outputs/shapley/slide_facts.json
Cần đã chạy bước 12–17 cho cả Euro 2024 (config.yaml) và World Cup 2022 (config_wc2022.yaml).
"""
import json
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
E, W = ROOT / "outputs" / "shapley", ROOT / "outputs" / "wc2022" / "shapley"


def col(df, c):
    return df[df.column == c].iloc[0]


def cov(df, prefix):
    return float(df[df.measure.str.startswith(prefix)].value.iloc[0])


def grp(df, prefix):
    return df[df.group.str.startswith(prefix)].iloc[0]


sel = json.loads((E / "selection.json").read_text(encoding="utf-8"))["selected"]
vsel = json.loads((E / "vaep_shap_selection.json").read_text(encoding="utf-8"))["selected"]
cmp_e, cmp_w = pd.read_csv(E / "credit_comparison.csv"), pd.read_csv(W / "credit_comparison.csv")
pf_e, pf_w = pd.read_csv(E / "credit_profile.csv"), pd.read_csv(W / "credit_profile.csv")
vc_e, vc_w = pd.read_csv(E / "vaep_shap_comparison.csv"), pd.read_csv(W / "vaep_shap_comparison.csv")
cv_e, cv_w = pd.read_csv(E / "vaep_shap_coverage.csv"), pd.read_csv(W / "vaep_shap_coverage.csv")
it_e, it_w = pd.read_csv(E / "interaction_summary.csv"), pd.read_csv(W / "interaction_summary.csv")
sa_e, sa_w = pd.read_csv(E / "seed_agreement.csv"), pd.read_csv(W / "seed_agreement.csv")
sr_e, sr_w = pd.read_csv(E / "seed_robustness.csv"), pd.read_csv(W / "seed_robustness.csv")
info = json.loads((E / "run_info.json").read_text(encoding="utf-8"))["summary"]
mc = pd.read_csv(ROOT / "outputs" / "model_comparison.csv")
bt = pd.read_csv(ROOT / "outputs" / "hc_alpha_by_target.csv")
ex = pd.read_csv(E / "waterfall_examples.csv")

LABEL = {sel: "Shapley trên GNN", "xai_norm": "GNNExplainer", "xgchain": "xGChain", "vaep_contrib": "VAEP-lite (Σ V(a))",
         "xt_contrib": "xT", "c_norm": "PageRank", "leave_one_out": "Bỏ-một-người (GNN)", "solo": "Một mình (GNN)",
         vsel: "TreeSHAP trên VAEP-lite", "vshap_action": "TreeSHAP-VAEP, mọi hành động"}


def rho_rows(cols):
    out = []
    for c in cols:
        e, w = col(cmp_e, c), col(cmp_w, c)
        out.append({"name": LABEL[c], "rho_e": float(e.rho_mean), "p_e": None if c == sel else float(e.shapley_minus_this_wilcoxon_p),
                    "rho_w": float(w.rho_mean), "p_w": None if c == sel else float(w.shapley_minus_this_wilcoxon_p)})
    return out


def profile_rows(df):
    out = []
    for r in df.itertuples():
        if r.column not in LABEL:
            continue
        num = lambda x: None if pd.isna(x) else float(x)
        out.append({"name": LABEL[r.column], "column": r.column, "rho": float(r.rho_xg_xa),
                    "buildup": None if r.column == "xgchain" else float(r.rho_buildup_nf), "stability": float(r.stability),
                    "share_nf": num(r.share_nonfinisher), "zero": num(r.zero_share), "sum_ratio": num(r.sum_ratio),
                    "deletion": num(r.deletion_drop)})
    return out


g0 = ex.groupby(["match_id", "possession"], sort=False)
groups = dict(list(g0))
first = groups.get((3930160, 54), next(iter(groups.values())))      # bàn thắng của Fabián Ruiz nếu có trong các ví dụ
facts = {
    "sel": sel, "vsel": vsel,
    "n_graphs": int(info[0]["n_graphs"]), "n_subsets": int(info[0]["n_subsets"]),
    "max_gap": max(m["max_efficiency_gap"] for m in info),
    "gat": {"auc_roc": float(mc[(mc.model == "GAT") & (mc.split == "test")].auc_roc_mean.iloc[0]),
            "auc_pr": float(mc[(mc.model == "GAT") & (mc.split == "test")].auc_pr_mean.iloc[0])},
    "vaep": {"auc_roc": float(mc[(mc.model == "VAEP-lite") & (mc.split == "test")].auc_roc_mean.iloc[0]),
             "auc_pr": float(mc[(mc.model == "VAEP-lite") & (mc.split == "test")].auc_pr_mean.iloc[0])},
    "n_tm_e": int(col(cmp_e, sel).n_team_matches), "n_tm_w": int(col(cmp_w, sel).n_team_matches),
    "rho_table": rho_rows([sel, "xai_norm", "xgchain", "vaep_contrib", "xt_contrib", "c_norm"]),
    "vshap": {"rho_e": float(col(vc_e, vsel).rho_mean), "p_e": float(col(vc_e, vsel).shapley_minus_this_wilcoxon_p),
              "rho_w": float(col(vc_w, vsel).rho_mean), "p_w": float(col(vc_w, vsel).shapley_minus_this_wilcoxon_p),
              "shap_e": float(col(vc_e, sel).rho_mean), "shap_w": float(col(vc_w, sel).rho_mean)},
    "coverage": {"players_e": cov(cv_e, "số cầu thủ trung bình"), "players_w": cov(cv_w, "số cầu thủ trung bình"),
                 "credited_w": cov(cv_w, "TreeSHAP-VAEP: số cầu thủ trung bình nhận"),
                 "zero_e": cov(cv_e, "TreeSHAP-VAEP: tỉ lệ cầu thủ tham gia"), "zero_w": cov(cv_w, "TreeSHAP-VAEP: tỉ lệ cầu thủ tham gia"),
                 "last_w": cov(cv_w, "TreeSHAP-VAEP: tỉ trọng |phần| thuộc về người thực hiện hành động cuối")},
    "nonfinisher": {"share_participants_w": float(pf_w.nonfinisher_share_of_participants.iloc[0]),
                    "n_shot_w": int(pf_w.n_shot_possessions.iloc[0]), "zero_label_w": float(pf_w.zero_label_share.iloc[0]),
                    "shap_w": float(col(pf_w, sel).share_nonfinisher), "vshap_w": float(col(pf_w, vsel).share_nonfinisher),
                    "shap_e": float(col(pf_e, sel).share_nonfinisher), "vshap_e": float(col(pf_e, vsel).share_nonfinisher),
                    "buildup_shap_w": float(col(pf_w, sel).rho_buildup_nf), "buildup_vshap_w": float(col(pf_w, vsel).rho_buildup_nf)},
    "profile_w": profile_rows(pf_w), "profile_e": profile_rows(pf_e),
    "deletion": {"random_w": float(pf_w.deletion_random.iloc[0]), "max_w": float(pf_w.deletion_max.iloc[0]),
                 "random_e": float(pf_e.deletion_random.iloc[0]), "max_e": float(pf_e.deletion_max.iloc[0])},
    "gx_stab_diff_w": {k: float(col(pf_w, "xai_norm")[k]) for k in ("d_stability", "d_stability_ci_low", "d_stability_ci_high")},
    "solo_p_w": float(col(pf_w, "solo").d_xg_xa_p),
    "interaction": {"abs_pair": float(grp(it_e, "mọi cặp").mean_abs_interaction), "abs_phi": float(grp(it_e, "|φ| trung bình").mean_abs_interaction),
                    "key_e": float(grp(it_e, "cặp (kiến tạo, sút): tương tác trung bình").mean_interaction),
                    "key_w": float(grp(it_w, "cặp (kiến tạo, sút): tương tác trung bình").mean_interaction),
                    "key_neg_w": 1 - float(grp(it_w, "cặp (kiến tạo, sút): tương tác trung bình").share_positive),
                    "key_pct_w": float(grp(it_w, "cặp (kiến tạo, sút): phân vị").mean_interaction),
                    "other_w": float(grp(it_w, "các cặp khác").mean_interaction),
                    "bottom": [{"team": r.team, "pair": f"{r.name_a} – {r.name_b}", "sum": float(r.interaction_sum),
                                "mean": float(r.interaction_mean), "n": int(r.n_possessions)}
                               for r in pd.read_csv(E / "interaction_bottom_pairs.csv").head(6).itertuples()],
                    "top": [{"team": r.team, "pair": f"{r.name_a} – {r.name_b}", "sum": float(r.interaction_sum),
                             "mean": float(r.interaction_mean), "n": int(r.n_possessions)}
                            for r in pd.read_csv(E / "interaction_top_pairs.csv").head(3).itertuples()]},
    "seeds": {"rows": [{"seed": r.score.replace("shap_seed", ""), "auc_pr": float(r.auc_pr), "rho_e": float(r.rho_xg_xa),
                        "stab_e": float(r.stability), "rho_w": float(sr_w.iloc[i].rho_xg_xa), "stab_w": float(sr_w.iloc[i].stability)}
                       for i, r in enumerate(sr_e.itertuples()) if r.score != "shap_seed_mean"],
              "season_min": float(min(sa_e.season_p90_spearman.min(), sa_w.season_p90_spearman.min())),
              "season_max": float(max(sa_e.season_p90_spearman.max(), sa_w.season_p90_spearman.max())),
              "team_min": float(sa_e.team_match_spearman_mean.min()), "team_max": float(sa_e.team_match_spearman_mean.max()),
              "poss_min": float(sa_e.possession_spearman_mean.min()), "poss_max": float(sa_e.possession_spearman_mean.max())},
    "alpha_xt": float(bt[bt.target.str.contains("xT")].alpha_star.iloc[0]),
    "example": {"match_id": int(first.match_id.iloc[0]), "possession": int(first.possession.iloc[0]), "team": str(first.team.iloc[0]),
                "v_empty": float(first.v_empty.iloc[0]), "y_hat": float(first.y_hat.iloc[0]),
                "players": [{"name": r.player, "phi": float(r.phi)} for r in first.sort_values("phi", ascending=False).itertuples()]},
}
(E / "slide_facts.json").write_text(json.dumps(facts, ensure_ascii=False, indent=1), encoding="utf-8")

# logo trường: lấy từ một báo cáo .docx (word/media/image1.png)
media = Path(__file__).resolve().parent / "media"
media.mkdir(exist_ok=True)
if not (media / "image1.png").exists():
    with zipfile.ZipFile(ROOT / "BaoCaoTienDo_0410-2026.docx") as z:
        (media / "image1.png").write_bytes(z.read("word/media/image1.png"))
print("Đã ghi", E / "slide_facts.json")
