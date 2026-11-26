"""Bước 14: đối chứng – chấm điểm cầu thủ bằng TreeSHAP trên VAEP-lite thay cho Shapley trên GNN.

Câu hỏi cần trả lời: VAEP-lite dự đoán tốt hơn GAT (AUC-ROC 0.95 so với 0.89) và là mô hình cây nên giải thích được
bằng TreeSHAP. Vậy sao không lấy TreeSHAP của VAEP-lite để chia công cho cầu thủ?

Cách làm. VAEP-lite dự đoán P(đội có cú sút trong 10 hành động kế tiếp) từ 46 đặc trưng của MỘT trạng thái: hành động
hiện tại (14 đặc trưng) và hai hành động liền trước (16 đặc trưng mỗi cái). TreeSHAP chia dự đoán của một trạng thái
cho 46 đặc trưng. Để ra điểm CẦU THỦ, mỗi đặc trưng được quy về người thực hiện hành động mà nó mô tả:
  * 12 đặc trưng "thuộc về hành động" (loại, toạ độ, hướng, khoảng cách và góc tới khung thành, kết quả, bị áp sát)
    → cầu thủ thực hiện hành động đó, nếu là đồng đội của đội giữ bóng;
  * hành động trước là của đối phương, hoặc không có hành động trước → ô "đối phương / không có";
  * thời gian, hiệp, khoảng cách thời gian, cờ cùng đội → ô "bối cảnh" (không của cầu thủ nào).

Ba cách chấm:
  A. ``vshap_state``  – chia dự đoán của CẢ possession. Điểm possession của VAEP-lite là Σ V(a) = P(sút) tại hành động
     cuối cùng trước điểm cắt (tổng lồng nhau), nên chia dự đoán của possession = TreeSHAP của trạng thái cuối.
     TreeSHAP can thiệp trên thang xác suất: Σ phần = P_cuối − E[P], cùng đơn vị với Shapley trên GNN.
     Chia V(a) = P_i − P_{i−1} của từng hành động theo TreeSHAP rồi cộng lại cũng ra đúng đại lượng này: các số hạng
     của hành động ở giữa triệt tiêu, chỉ còn ba hành động cuối.
  B. ``vshap_action`` – với MỌI hành động của possession, lấy phần TreeSHAP của khối "hành động hiện tại" cho người
     thực hiện. Thang log-odds (TreeSHAP theo đường đi của cây). Không cộng thành dự đoán của possession.
  C. ``vshap_action_all`` – như B nhưng tính cả hai khối "hành động trước" cho chủ của chúng.

Đánh giá giống bước 12: Spearman với xG + xA theo (trận, đội), biến thể chọn trên val; kiểm định ghép cặp với Shapley
đã chọn ở bước 12; độ ổn định hai nửa; và độ phủ – bao nhiêu cầu thủ của possession nhận được phần khác 0.

Dùng: python -X utf8 scripts/14_vaep_treeshap.py [config.yaml] [--source-config config.yaml]
      Giải ngoài: VAEP-lite khớp trên train của giải nguồn rồi áp dụng nguyên trạng (như GNN ở bước 10).
Đầu ra (outputs/shapley/): vaep_shap_comparison.csv, vaep_shap_coverage.csv, vaep_shap_player_match.csv,
      vaep_shap_possession.parquet, vaep_shap_selection.json
"""
import argparse
import json
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.baselines.vaep_lite import BASE_FEATURES, VaepLite, _action_frame, _features  # noqa: E402
from xai_football.config import load_config, resolve, set_seed  # noqa: E402
from xai_football.credit import KEY, paired_test, per_team_rho, split_half_stability  # noqa: E402
from xai_football.data.possessions import cut_bound  # noqa: E402
from xai_football.hybrid import mean_spearman  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("vaep_shap")

CONTEXT_FEATURES = ("t", "period")           # không mô tả việc cầu thủ làm
OPPONENT, CONTEXT = -1, -2                   # mã ô "đối phương / không có hành động trước" và "bối cảnh"
VARIANTS = {"vshap_state": "TreeSHAP trên VAEP-lite – chia dự đoán của possession (trạng thái cuối, thang xác suất)",
            "vshap_action": "TreeSHAP trên VAEP-lite – mọi hành động, khối hành động hiện tại (log-odds)",
            "vshap_action_all": "TreeSHAP trên VAEP-lite – mọi hành động, cả ba khối (log-odds)"}
TARGET = "xg_xa"


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default=None)
    ap.add_argument("--source-config", default=None, help="config của giải nguồn (khớp VAEP-lite, chọn biến thể)")
    ap.add_argument("--background", type=int, default=100, help="số trạng thái nền (train giải nguồn) cho TreeSHAP can thiệp")
    ap.add_argument("--stage", default="all", choices=["state", "action", "all"],
                    help="chạy dài: 'state' rồi 'action' chỉ tính và lưu tạm SHAP rồi thoát; 'all' dùng lại phần đã lưu")
    return ap.parse_args()


def feature_blocks(n_prev: int) -> list[tuple[list[int], list[int]]]:
    """Mỗi khối (hiện tại, trước 1, trước 2): (chỉ số đặc trưng thuộc về hành động, chỉ số đặc trưng bối cảnh)."""
    nb = len(BASE_FEATURES)
    own = [i for i, f in enumerate(BASE_FEATURES) if f not in CONTEXT_FEATURES]
    ctx = [i for i, f in enumerate(BASE_FEATURES) if f in CONTEXT_FEATURES]
    blocks = [(own, ctx)]
    for k in range(1, n_prev + 1):
        off = nb + (k - 1) * (nb + 2)                      # mỗi khối trước có thêm dt và same_team
        blocks.append(([off + i for i in own], [off + i for i in ctx] + [off + nb, off + nb + 1]))
    return blocks


def assign(rows: np.ndarray, sv: np.ndarray, af: pd.DataFrame, blocks, lags: list[int]) -> pd.DataFrame:
    """Quy SHAP [len(rows), F] của các trạng thái ``rows`` (vị trí trong ``af``) về cầu thủ.

    Trả bảng dài (match_id, possession, team, player_id, lag, credit); player_id = OPPONENT / CONTEXT cho hai ô chung."""
    match = af["match_id"].to_numpy()
    team = af["team"].to_numpy(dtype=object)
    pid = af["player_id"].to_numpy(dtype=np.float64).astype(np.int64)
    poss = af["possession"].to_numpy()
    out = []
    ctx_total = np.zeros(len(rows))
    for k, (own, ctx) in enumerate(blocks):
        ctx_total += sv[:, ctx].sum(1)
        credit = sv[:, own].sum(1)
        if k not in lags:                                   # khối không được chấm → dồn vào bối cảnh
            ctx_total += credit
            continue
        j = rows - k
        ok = j >= 0
        j = np.where(ok, j, 0)
        mate = ok & (match[j] == match[rows]) & (team[j] == team[rows])
        owner = np.where(mate, pid[j], OPPONENT)
        out.append(pd.DataFrame({"match_id": match[rows], "possession": poss[rows], "team": team[rows],
                                 "player_id": owner, "lag": k, "credit": credit}))
    out.append(pd.DataFrame({"match_id": match[rows], "possession": poss[rows], "team": team[rows],
                             "player_id": CONTEXT, "lag": -1, "credit": ctx_total}))
    return pd.concat(out, ignore_index=True)


if __name__ == "__main__":
    args = parse_args()
    cfg = load_config(args.config)
    external = args.source_config is not None
    src_cfg = load_config(args.source_config) if external else cfg
    set_seed(cfg["seed"])
    proc, out = resolve(cfg, "data.processed_dir"), resolve(cfg, "outputs_dir")
    src_proc, src_out = resolve(src_cfg, "data.processed_dir"), resolve(src_cfg, "outputs_dir")
    sdir = out / "shapley"
    import shap

    # ---------------- VAEP-lite: khớp trên train của giải nguồn (như bước 06) ----------------
    t0 = time.time()
    src_events = pd.read_parquet(src_proc / "events.parquet")
    src_split = json.load(open(src_proc / "split.json", encoding="utf-8"))
    vaep = VaepLite(horizon=int(src_cfg["vaep_lite"]["horizon"]), seed=src_cfg["seed"])
    train_ev = src_events[src_events["match_id"].isin(src_split["train"])]
    vaep.fit(train_ev)
    log.info("VAEP-lite khớp trên %d hành động train (%d cây, %.0fs)", vaep.n_train_, vaep.model.n_iter_, time.time() - t0)
    rng = np.random.default_rng(src_cfg["seed"])
    Xtr = _features(_action_frame(train_ev), vaep.n_prev)
    bg = Xtr[rng.choice(len(Xtr), size=min(args.background, len(Xtr)), replace=False)]

    events = src_events if not external else pd.read_parquet(proc / "events.parquet")
    poss = pd.read_parquet(proc / "possessions.parquet")
    af = _action_frame(events)
    X = _features(af, vaep.n_prev)
    af["pos"] = np.arange(len(af))
    blocks = feature_blocks(vaep.n_prev)

    # ---------------- chọn hành động: đội giữ bóng, trước điểm cắt, possession có đồ thị ----------------
    shap_gnn = pd.read_parquet(sdir / "player_shapley_mean.parquet")
    graph_keys = shap_gnn[["match_id", "possession"]].drop_duplicates()
    cut = poss[["match_id", "possession"]].copy()
    cut["_cut"] = [cut_bound(r) for r in poss.itertuples(index=False)]
    sel = af[af["team"] == af["possession_team"]].merge(cut, on=["match_id", "possession"], how="inner")
    sel = sel[sel["index"] < sel["_cut"]].merge(graph_keys, on=["match_id", "possession"], how="inner")
    rows_all = np.sort(sel["pos"].to_numpy())
    rows_last = np.sort(sel.groupby(["match_id", "possession"])["pos"].max().to_numpy())
    log.info("%d hành động của %d possession có đồ thị (%d possession có đồ thị tổng cộng)", len(rows_all), len(rows_last),
             len(graph_keys))

    p_last = vaep.model.predict_proba(X[rows_last])[:, 1]
    if not external:                                        # điểm possession của bước 06 phải khớp P tại trạng thái cuối
        ref = pd.read_csv(out / "vaep_possession_scores.csv")[["match_id", "possession", "vaep_sum"]]
        chk = pd.DataFrame({"match_id": af["match_id"].to_numpy()[rows_last], "possession": af["possession"].to_numpy()[rows_last],
                            "p_last": p_last}).merge(ref, on=["match_id", "possession"])
        gap = float((chk.p_last - chk.vaep_sum).abs().max())
        log.info("Kiểm tra tổng lồng nhau: |Σ V(a) − P_cuối| lớn nhất = %.2e trên %d possession", gap, len(chk))
        assert gap < 1e-9, "điểm possession của bước 06 không khớp P tại trạng thái cuối"

    # ---------------- A. TreeSHAP can thiệp, thang xác suất, trạng thái cuối ----------------
    def cached(name: str, rows: np.ndarray, compute):
        """SHAP của ``rows``: đọc file tạm nếu khớp đúng các trạng thái này, không thì tính rồi lưu."""
        path = sdir / f"_cache_{name}.npz"
        if path.exists():
            z = np.load(path)
            if np.array_equal(z["rows"], rows):
                log.info("Dùng lại %s", path.name)
                return z["sv"], float(z["base"])
        sv, base = compute()
        np.savez_compressed(path, rows=rows, sv=sv.astype(np.float64), base=base)
        return sv, base

    def compute_state():
        ex = shap.TreeExplainer(vaep.model, data=shap.maskers.Independent(bg, max_samples=len(bg)),
                                model_output="probability", feature_perturbation="interventional")
        return np.asarray(ex.shap_values(X[rows_last], check_additivity=False)), float(np.ravel(ex.expected_value)[-1])

    def compute_action():
        ex = shap.TreeExplainer(vaep.model)
        sv = np.concatenate([np.asarray(ex.shap_values(X[rows_all[a:a + 20000]], check_additivity=False))
                             for a in range(0, len(rows_all), 20000)])
        return sv, float(np.ravel(ex.expected_value)[-1])

    if args.stage == "action":
        cached("vshap_action", rows_all, compute_action)
        raise SystemExit(0)
    t0 = time.time()
    sv_state, base_p = cached("vshap_state", rows_last, compute_state)
    if args.stage == "state":
        raise SystemExit(0)
    add_gap = np.abs(sv_state.sum(1) + base_p - p_last)
    log.info("A: TreeSHAP can thiệp cho %d trạng thái cuối (%.0fs); E[P] = %.4f; sai lệch cộng tính trung bình %.2e, lớn nhất %.2e",
             len(rows_last), time.time() - t0, base_p, add_gap.mean(), add_gap.max())
    long_state = assign(rows_last, sv_state, af, blocks, lags=[0, 1, 2])

    # ---------------- B, C. TreeSHAP theo đường đi, thang log-odds, mọi hành động ----------------
    t0 = time.time()
    sv_act, _ = cached("vshap_action", rows_all, compute_action)
    log.info("B, C: TreeSHAP theo đường đi cho %d hành động (%.0fs)", len(rows_all), time.time() - t0)
    long_act = assign(rows_all, sv_act, af, blocks, lags=[0])
    long_act_all = assign(rows_all, sv_act, af, blocks, lags=[0, 1, 2])

    def player_match(long: pd.DataFrame, name: str) -> pd.DataFrame:
        d = long[long.player_id > 0]
        return d.groupby(KEY, sort=True)["credit"].sum().rename(name).reset_index()

    # ---------------- điểm cầu thủ theo trận, ghép vào khung của bước 12 ----------------
    df = pd.read_csv(sdir / "player_match_all.csv")
    df["player_id"] = df["player_id"].astype("int64")
    df = df.drop(columns=[c for c in VARIANTS if c in df.columns])
    for name, long in (("vshap_state", long_state), ("vshap_action", long_act), ("vshap_action_all", long_act_all)):
        df = df.merge(player_match(long, name), on=KEY, how="left")
        df[name] = df[name].fillna(0.0)
    df[KEY + ["player", "split", "minutes", TARGET, *VARIANTS]].to_csv(sdir / "vaep_shap_player_match.csv", index=False)
    poss_tab = long_state.groupby(["match_id", "possession", "team", "player_id"], sort=True)["credit"].sum().reset_index()
    poss_tab.to_parquet(sdir / "vaep_shap_possession.parquet", index=False)

    # ---------------- độ phủ: bao nhiêu cầu thủ của possession được chia phần? ----------------
    g = shap_gnn[["match_id", "possession", "player_id", "phi", "n_players"]].merge(
        poss_tab[poss_tab.player_id > 0][["match_id", "possession", "player_id", "credit"]],
        on=["match_id", "possession", "player_id"], how="left")
    g["has_vshap"] = g["credit"].fillna(0.0).abs() > 1e-12
    g["has_gnn"] = g["phi"].abs() > 1e-12
    per = g.groupby(["match_id", "possession"]).agg(n_players=("n_players", "first"), n_vshap=("has_vshap", "sum"),
                                                    n_gnn=("has_gnn", "sum")).reset_index()
    # mức tập trung: phần lớn nhất chiếm bao nhiêu tổng |phần| của các cầu thủ trong possession
    def top_share(d: pd.DataFrame, col: str) -> float:
        a = d.assign(a=d[col].abs()).groupby(["match_id", "possession"])["a"].agg(["max", "sum"])
        a = a[a["sum"] > 0]
        return float((a["max"] / a["sum"]).mean())
    conc_v = top_share(poss_tab[poss_tab.player_id > 0], "credit")
    conc_g = top_share(shap_gnn, "phi")
    tot = long_state.assign(a=long_state.credit.abs())
    share = tot.groupby(np.where(tot.player_id == CONTEXT, "bối cảnh", np.where(tot.player_id == OPPONENT, "đối phương / không có",
                        np.where(tot.lag == 0, "người thực hiện hành động cuối", "người thực hiện 2 hành động trước đó"))))["a"].sum()
    share = share / share.sum()
    cov = [{"measure": "số cầu thủ trung bình của một possession (đỉnh của đồ thị)", "value": per.n_players.mean()},
           {"measure": "TreeSHAP-VAEP: số cầu thủ trung bình nhận phần khác 0", "value": per.n_vshap.mean()},
           {"measure": "TreeSHAP-VAEP: số cầu thủ nhiều nhất nhận phần khác 0", "value": float(per.n_vshap.max())},
           {"measure": "TreeSHAP-VAEP: tỉ lệ cầu thủ tham gia possession nhận phần = 0", "value": 1 - g.has_vshap.mean()},
           {"measure": "TreeSHAP-VAEP: tỉ lệ possession có ít nhất một cầu thủ tham gia nhận phần = 0",
            "value": float((per.n_vshap < per.n_players).mean())},
           {"measure": "Shapley trên GNN: số cầu thủ trung bình nhận phần khác 0", "value": per.n_gnn.mean()},
           {"measure": "Shapley trên GNN: tỉ lệ cầu thủ tham gia possession nhận phần = 0", "value": 1 - g.has_gnn.mean()},
           {"measure": "TreeSHAP-VAEP: tỉ trọng |phần| trung bình của cầu thủ được nhiều nhất trong possession", "value": conc_v},
           {"measure": "Shapley trên GNN: tỉ trọng |phần| trung bình của cầu thủ được nhiều nhất trong possession", "value": conc_g},
           {"measure": "TreeSHAP-VAEP: sai lệch cộng tính trung bình |Σ phần + E[P] − P_cuối|", "value": float(add_gap.mean())},
           {"measure": "TreeSHAP-VAEP: sai lệch cộng tính lớn nhất", "value": float(add_gap.max())},
           {"measure": "TreeSHAP-VAEP: E[P] trên tập nền", "value": base_p},
           {"measure": "số possession", "value": float(len(per))}, {"measure": "số hành động được giải thích (B, C)", "value": float(len(rows_all))}]
    cov += [{"measure": f"TreeSHAP-VAEP: tỉ trọng |phần| thuộc về {k}", "value": float(v)} for k, v in share.items()]
    cov = pd.DataFrame(cov)
    cov.to_csv(sdir / "vaep_shap_coverage.csv", index=False)

    # ---------------- so sánh: Spearman với xG + xA, kiểm định ghép cặp với Shapley, độ ổn định ----------------
    sel_shap = json.loads((resolve(src_cfg, "outputs_dir") / "shapley" / "selection.json").read_text(encoding="utf-8"))["selected"]
    if external:
        chosen = json.loads((src_out / "shapley" / "vaep_shap_selection.json").read_text(encoding="utf-8"))["selected"]
        eval_df, eval_name = df, "mọi trận (giải ngoài)"
    else:
        val = df[df.split == "val"]
        rho_val = {c: mean_spearman(val, c, TARGET)[0] for c in VARIANTS}
        chosen = max(rho_val, key=rho_val.get)
        (sdir / "vaep_shap_selection.json").write_text(json.dumps({"selected": chosen, "rho_val": rho_val,
                                                                   "criterion": "Spearman với xG + xA trên val"},
                                                                  ensure_ascii=False, indent=2), encoding="utf-8")
        eval_df, eval_name = df[df.split == "test"], "test"
    names = {sel_shap: "Shapley chính xác trên GNN (biến thể đã chọn ở bước 12)", **VARIANTS,
             "vaep_contrib": "Đóng góp VAEP-lite gốc (Σ V(a), không dùng TreeSHAP)",
             "xai_norm": "GNNExplainer (trọng số cạnh quy về cầu thủ)"}
    stab_src = {"xai_norm": "xai_raw" if "xai_raw" in df.columns else "xai_norm"}
    stab = split_half_stability(df, [stab_src.get(c, c) for c in names]).assign(column=list(names)).set_index("column")
    rho_sel = per_team_rho(eval_df, sel_shap, TARGET)
    rows = []
    for c, name in names.items():
        m, s, n = mean_spearman(eval_df, c, TARGET)
        row = {"method": name, "column": c, "selected_on_val": c == chosen, "rho_mean": m, "rho_std": s, "n_team_matches": n,
               "rho_vs_xgbuildup": mean_spearman(eval_df, c, "xgbuildup")[0] if "xgbuildup" in eval_df else np.nan,
               "stability": float(stab.loc[c, "rho_split_half"]), "stability_ci_low": float(stab.loc[c, "ci_low"]),
               "stability_ci_high": float(stab.loc[c, "ci_high"])}
        if not external and c in VARIANTS:
            row["rho_val"] = rho_val[c]
        if c != sel_shap:
            row.update({f"shapley_minus_this_{k}": v for k, v in paired_test(rho_sel, per_team_rho(eval_df, c, TARGET)).items()})
        rows.append(row)
    comp = pd.DataFrame(rows)
    comp.to_csv(sdir / "vaep_shap_comparison.csv", index=False)

    print(f"\n=== TreeSHAP trên VAEP-lite so với Shapley trên GNN – Spearman với xG + xA, {eval_name} ===")
    print(f"Biến thể TreeSHAP-VAEP dùng để kết luận: {chosen}")
    print(comp.drop(columns="method").to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print("\n=== Độ phủ và tính cộng ===")
    print(cov.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
    print(f"\nKết quả lưu tại {sdir}")
