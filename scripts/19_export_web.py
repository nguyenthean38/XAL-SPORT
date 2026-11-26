"""Bước 19: xuất kết quả kiểm thử World Cup 2022 thành dữ liệu cho trang web (thư mục web/).

Không tính lại số nào: mọi con số trên web đều đọc từ file kết quả của các bước 10 – 18. Dữ liệu được ghi thành file
.js (gán vào biến toàn cục) thay cho .json để trang mở được trực tiếp bằng cách bấm đúp index.html, không cần máy chủ.

  web/data/core.js        – số liệu tổng hợp: nguồn gốc, dự đoán, hồ sơ các cách ghi công, cầu thủ, danh sách trận
  web/data/m/<trận>.js    – từng trận: mọi pha bóng (đồ thị, chuỗi sự kiện mô hình được thấy, cú sút mô hình không được
                            thấy) và BẢNG v(S) ĐẦY ĐỦ của 2^n nhóm con (float64, base64) để trang web tính lại giá trị
                            Shapley và cho bật / tắt từng cầu thủ đúng theo mô hình
  web/data/verify.json    – mẫu đối chiếu cho web/tests/verify_data.mjs (φ tính bằng JavaScript so với bước 11)

Dùng: python -X utf8 scripts/19_export_web.py config_wc2022.yaml --source-config config.yaml
Cần đã chạy bước 10 – 18 cho World Cup 2022.
"""
import argparse
import base64
import json
import logging
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve  # noqa: E402
from xai_football.data.possessions import POSITION_GROUPS, cut_bound  # noqa: E402
from xai_football.explain.shapley import _raw_pass_count  # noqa: E402
from xai_football.graphs.possession_graph import EDGE_FEATURES, NODE_FEATURES  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("export_web")

PKEY = ["match_id", "possession"]
KEY = ["match_id", "team", "player_id"]
EVENT_CODE = {"Pass": 0, "Carry": 1, "Dribble": 2}          # mã loại sự kiện trong chuỗi; còn lại = 3 (chạm bóng khác)
PM_COLS = ["minutes", "shap_n_poss", "shap_mean", "xai_raw", "xg", "xa", "xg_xa", "xgchain", "xgbuildup", "vaep_contrib",
           "xt_contrib", "c_norm", "leave_one_out", "solo", "vshap_state"]


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default="config_wc2022.yaml")
    ap.add_argument("--source-config", default="config.yaml")
    ap.add_argument("--out", default="web/data")
    return ap.parse_args()


def clean(o):
    """Chuyển về kiểu JSON thuần; NaN / inf → null."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if o is pd.NA or o is None:
        return None
    return o


def records(df: pd.DataFrame) -> list[dict]:
    return clean(df.astype(object).where(df.notna(), None).to_dict("records"))


def csv(path: Path) -> list[dict]:
    return records(pd.read_csv(path))


def r(v, nd: int = 4):
    return None if v is None or not np.isfinite(v) else round(float(v), nd)


def write_js(path: Path, call: str, obj) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = f"{call}({json.dumps(clean(obj), ensure_ascii=False, separators=(',', ':'))});\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return len(text.encode("utf-8"))


def display_names(lineups: pd.DataFrame, events: pd.DataFrame) -> dict[int, str]:
    """Tên hiển thị: biệt danh trong bảng đội hình StatsBomb nếu có, không thì họ tên đầy đủ (như bước 12)."""
    names = events.dropna(subset=["player_id"]).drop_duplicates("player_id").set_index("player_id")["player"].to_dict()
    names = {int(k): str(v) for k, v in names.items()}
    lu = lineups.dropna(subset=["nickname"]).drop_duplicates("player_id")
    names.update({int(k): str(v) for k, v in zip(lu.player_id, lu.nickname)})
    return names


if __name__ == "__main__":
    args = parse_args()
    cfg, src = load_config(args.config), load_config(args.source_config)
    root = Path(cfg["_root"])
    proc, out, raw = resolve(cfg, "data.processed_dir"), resolve(cfg, "outputs_dir"), resolve(cfg, "data.raw_dir")
    out_s = resolve(src, "outputs_dir")
    sdir, fdir = out / "shapley", out / "full_test"
    web = root / args.out
    if (web / "m").exists():
        shutil.rmtree(web / "m")
    (web / "m").mkdir(parents=True, exist_ok=True)

    events = pd.read_parquet(proc / "events.parquet")
    poss = pd.read_parquet(proc / "possessions.parquet")
    matches = pd.read_parquet(raw / "matches.parquet").sort_values(["match_date", "kick_off"]).reset_index(drop=True)
    lineups = pd.read_parquet(raw / "lineups")
    names = display_names(lineups, events)
    jersey = {(int(m), int(p)): int(j) for m, p, j in zip(lineups.match_id, lineups.player_id, lineups.jersey)}
    full_name = {int(k): str(v) for k, v in lineups.drop_duplicates("player_id").set_index("player_id")["player"].items()}

    # ------------------------------------------------------------------ #
    # cầu thủ – trận: khung của bước 12 + TreeSHAP-VAEP (14) + bỏ-một-người / một mình (15) + xG, xA tách riêng (03)
    # ------------------------------------------------------------------ #
    pm = pd.read_csv(sdir / "player_match_all.csv")
    pm["player_id"] = pm["player_id"].astype("int64")
    v = pd.read_csv(sdir / "vaep_shap_player_match.csv")[KEY + ["vshap_state"]]
    pm = pm.merge(v, on=KEY, how="left")
    marg = pd.read_parquet(sdir / "player_marginals.parquet")
    pm = pm.merge(marg.groupby(KEY)[["leave_one_out", "solo"]].sum().reset_index(), on=KEY, how="left")
    xt = pd.read_csv(out / "xt_player_match.csv")[KEY + ["xg", "xa"]]
    xt["player_id"] = xt["player_id"].astype("int64")
    pm = pm.merge(xt, on=KEY, how="left").fillna({c: 0.0 for c in ("vshap_state", "leave_one_out", "solo", "xg", "xa")})
    assert np.allclose(pm.xg + pm.xa, pm.xg_xa, atol=1e-9), "xG + xA tách riêng không khớp cột xg_xa"
    teams = sorted(set(matches.home_team) | set(matches.away_team))
    team_ix = {t: i for i, t in enumerate(teams)}
    pos_ix = {g: i for i, g in enumerate(POSITION_GROUPS)}
    pm_rows = [[int(x.match_id), int(x.player_id), team_ix[x.team], pos_ix[x.position_group],
                *[r(getattr(x, c), 5) if c not in ("minutes", "shap_n_poss") else int(getattr(x, c)) for c in PM_COLS]]
               for x in pm.itertuples(index=False)]
    players = {}
    for pid in sorted(set(pm.player_id) | {int(p) for p in events.player_id.dropna().unique()}):
        players[pid] = [names.get(pid, str(pid)), full_name.get(pid, names.get(pid, str(pid)))]

    # ------------------------------------------------------------------ #
    # từng trận
    # ------------------------------------------------------------------ #
    graphs = []
    for s in ("train", "val", "test"):
        gs = torch.load(proc / "graphs" / f"{s}.pt", weights_only=False)
        for g in gs:
            g.split = s
        graphs.extend(gs)
    npz = np.load(fdir / "v_tables_mean.npz")
    v_all, offs = npz["v"], npz["offsets"]
    assert [(int(g.match_id), int(g.possession)) for g in graphs] == list(zip(npz["match_id"].tolist(), npz["possession"].tolist())), \
        "thứ tự bảng v(S) không khớp thứ tự đồ thị"
    pred = pd.read_csv(fdir / "predictions.csv").set_index(PKEY)
    edge = pd.read_parquet(out / "explanations" / "edge_importance_gat.parquet")
    w_by = {k: g["w_e"].to_numpy() for k, g in edge.groupby(PKEY, sort=False)}
    vp = pd.read_parquet(sdir / "vaep_shap_possession.parquet")
    tv_by = {k: dict(zip(g.player_id.astype(int), g.credit)) for k, g in vp.groupby(PKEY, sort=False)}
    shap_old = pd.read_parquet(sdir / "player_shapley_mean.parquet")
    phi_by = {k: dict(zip(g.player_id.astype(int), g.phi)) for k, g in shap_old.groupby(PKEY, sort=False)}
    poss_ix = poss.set_index(PKEY)

    ev = events.sort_values(["match_id", "possession", "period", "timestamp", "index"], kind="mergesort")
    ev_team = ev[ev["team"] == ev["possession_team"]]
    grp_team = ev_team.groupby(PKEY, sort=False).indices
    pass_id_player = events.loc[events["type"] == "Pass"].set_index("id")["player_id"]

    ix_x, ix_y = NODE_FEATURES.index("mean_x"), NODE_FEATURES.index("mean_y")
    ix_pos = [NODE_FEATURES.index(f"pos_{g}") for g in POSITION_GROUPS]
    e_cnt, e_cmp = EDGE_FEATURES.index("count"), EDGE_FEATURES.index("completion")

    by_match: dict[int, list] = {}
    verify, n_shot_seen = [], 0
    for gi, g in enumerate(graphs):
        mid, pid_ = int(g.match_id), int(g.possession)
        key = (mid, pid_)
        prow = poss_ix.loc[key]
        pids = [int(p) for p in g.player_ids.tolist()]
        n = len(pids)
        vt = v_all[offs[gi]:offs[gi + 1]]
        assert len(vt) == 1 << n
        idx = {p: i for i, p in enumerate(pids)}
        x = g.x.numpy()
        src_i, dst_i = g.edge_index.numpy()
        ea = g.edge_attr.numpy()
        n_pass = _raw_pass_count(g)
        w = w_by[key]
        assert len(w) == len(src_i)
        edges = [[int(a), int(b), int(round(float(ea[k, e_cnt]) * n_pass)), r(ea[k, e_cmp], 3), r(w[k], 5)]
                 for k, (a, b) in enumerate(zip(src_i, dst_i))]
        tv = tv_by.get(key, {})

        # chuỗi sự kiện mô hình được thấy: của đội giữ bóng, index < điểm cắt (đúng bộ lọc của bước 05)
        ge = ev_team.iloc[grp_team[key]]
        seen = ge[(ge["index"] < cut_bound(prow)) & ge["player_id"].notna()]
        seq = []
        for e in seen.itertuples(index=False):
            if e.type == "Ball Receipt*" or not np.isfinite(e.x):
                continue
            code = EVENT_CODE.get(e.type, 3)
            ok = 1 if (e.type != "Pass" or e.pass_outcome == "Complete") else 0
            ex, ey = (r(e.end_x, 3), r(e.end_y, 3)) if code in (0, 1) and np.isfinite(e.end_x) else (None, None)
            seq.append([code, idx.get(int(e.player_id), -1), r(e.x, 3), r(e.y, 3), ex, ey, ok])
        first = seen.iloc[0] if len(seen) else ge.iloc[0]

        # cú sút đầu tiên của pha bóng: nằm SAU điểm cắt, mô hình không được thấy
        shot = None
        shots = ge[ge["type"] == "Shot"].sort_values("index")
        if len(shots):
            s0 = shots.iloc[0]
            assist = pass_id_player.get(s0.shot_key_pass_id) if isinstance(s0.shot_key_pass_id, str) else None
            shot = {"p": int(s0.player_id), "xg": r(s0.shot_statsbomb_xg, 4), "o": str(s0.shot_outcome),
                    "x": r(s0.x, 3), "y": r(s0.y, 3), "ex": r(s0.end_x, 3), "ey": r(s0.end_y, 3),
                    "a": int(assist) if assist is not None and np.isfinite(assist) else None, "n": int(len(shots))}
            n_shot_seen += 1
        pr = pred.loc[key]
        rec = {
            "id": pid_, "t": team_ix[str(g.team)], "pe": int(prow.period), "mi": int(first.minute), "se": int(first.second),
            "pp": str(prow.play_pattern), "y": int(prow.y), "g": int(bool(prow.has_goal)), "xg": r(prow.sum_xg, 4),
            "sp": g.split, "yh": float(vt[-1]), "v0": float(vt[0]),
            "alt": [r(pr.gcn_42, 5), r(pr.gat_mean, 5), r(pr.xt_euro, 5), r(pr.vaep_euro, 5)],
            "pl": pids, "px": [r(float(x[i, ix_x]), 3) for i in range(n)], "py": [r(float(x[i, ix_y]), 3) for i in range(n)],
            "pg": [int(np.argmax(x[i, ix_pos])) for i in range(n)],
            "e": edges, "tv": [r(tv.get(p, 0.0), 5) for p in pids], "tvc": [r(tv.get(-2, 0.0), 5), r(tv.get(-1, 0.0), 5)],
            "ev": seq, "sh": shot,
            "v": base64.b64encode(np.ascontiguousarray(vt, dtype="<f8").tobytes()).decode("ascii"),
        }
        by_match.setdefault(mid, []).append(rec)
        if gi % 97 == 0:                                   # mẫu đối chiếu cho kiểm thử phía JavaScript
            verify.append({"match_id": mid, "possession": pid_, "phi": [float(phi_by[key][p]) for p in pids]})

    stage_order = {"Group Stage": 0, "Round of 16": 1, "Quarter-finals": 2, "Semi-finals": 3, "3rd Place Final": 4, "Final": 5}
    per_match = pd.read_csv(fdir / "classification_per_match.csv").set_index("match_id")
    match_list, total_bytes = [], 0
    for m in matches.itertuples(index=False):
        mid = int(m.match_id)
        ps = sorted(by_match.get(mid, []), key=lambda d: (d["pe"], d["mi"], d["se"], d["id"]))
        roster = {}
        for p in ps:
            for pid in p["pl"]:
                roster[pid] = jersey.get((mid, pid))
            if p["sh"]:
                roster.setdefault(p["sh"]["p"], jersey.get((mid, p["sh"]["p"])))
        size = write_js(web / "m" / f"{mid}.js", "WC_MATCH", {"id": mid, "jersey": roster, "poss": ps})
        total_bytes += size
        pmr = per_match.loc[mid]
        match_list.append({"id": mid, "date": str(m.match_date), "stage": str(m.competition_stage), "so": stage_order[str(m.competition_stage)],
                           "home": team_ix[m.home_team], "away": team_ix[m.away_team], "hs": int(m.home_score), "as": int(m.away_score),
                           "stadium": str(m.stadium), "n": len(ps), "n_shot": int(sum(p["y"] for p in ps)),
                           "n_goal": int(sum(p["g"] for p in ps)), "auc_roc": r(pmr.auc_roc, 4), "auc_pr": r(pmr.auc_pr, 4), "kb": round(size / 1024)})
    log.info("%d trận, %d pha bóng (%d có cú sút), dữ liệu trận %.1f MB", len(match_list), len(graphs), n_shot_seen, total_bytes / 1e6)

    # ------------------------------------------------------------------ #
    # core: số liệu tổng hợp
    # ------------------------------------------------------------------ #
    jl = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))  # noqa: E731
    prov = jl(fdir / "provenance.json")
    core = {
        "generated_at": prov["generated_at"],
        "provenance": prov,
        "summary": jl(fdir / "summary.json"),
        "shapley_info": jl(fdir / "shapley_info.json"),
        "baseline_info": jl(fdir / "baseline_info.json"),
        "explainer_repro": jl(fdir / "explainer_repro.json"),
        "explain_cfg": {"fidelity_topk": float(src["explain"]["fidelity_topk"])},
        "selection": {"shapley": jl(out_s / "shapley" / "selection.json"), "vaep_shap": jl(out_s / "shapley" / "vaep_shap_selection.json"),
                      "variants_val_euro": csv(out_s / "shapley" / "variant_selection.csv")},
        "prediction": {
            "metrics": csv(fdir / "classification_metrics.csv"), "seeds": csv(fdir / "classification_summary_seeds.csv"),
            "ci": csv(fdir / "classification_ci.csv"), "breakdown": csv(fdir / "classification_breakdown.csv"),
            "curves": jl(fdir / "curves.json"),
            "euro_benchmark": csv(out_s / "model_comparison.csv"),
        },
        "credit": {
            "profile": csv(sdir / "credit_profile.csv"), "profile_euro": csv(out_s / "shapley" / "credit_profile.csv"),
            "comparison": csv(sdir / "credit_comparison.csv"), "comparison_euro": csv(out_s / "shapley" / "credit_comparison.csv"),
            "stability": csv(sdir / "stability.csv"),
            "deletion": csv(fdir / "deletion_all.csv"),
            "seed_robustness": csv(sdir / "seed_robustness.csv"), "seed_agreement": csv(sdir / "seed_agreement.csv"),
            "interaction_summary": csv(sdir / "interaction_summary.csv"),
            "interaction_top": csv(sdir / "interaction_top_pairs.csv"), "interaction_bottom": csv(sdir / "interaction_bottom_pairs.csv"),
            "vaep_coverage": csv(sdir / "vaep_shap_coverage.csv"),
            "awards_check": csv(sdir / "awards_check.csv"), "awards_summary": csv(sdir / "awards_summary.csv"),
            "explainer_metrics": csv(fdir / "explainer_metrics.csv"),
            "sanity": csv(sdir / "sanity_mean.csv"),
            "generalization_hc": csv(out / "generalization_hc.csv"),
        },
        "teams": teams, "positions": list(POSITION_GROUPS),
        "matches": match_list,
        "players": players,
        "pm_cols": ["match_id", "player_id", "team", "pos", *PM_COLS],
        "pm": pm_rows,
        "season_ranking_check": records(pd.read_csv(sdir / "season_ranking.csv")[["player_id", "matches", "minutes", "shap", "shap_rank", "shap_rank_pos"]]),
    }
    size = write_js(web / "core.js", "WC_CORE", core)
    (web / "verify.json").write_text(json.dumps(verify), encoding="utf-8")
    log.info("core.js %.2f MB; tổng dữ liệu web %.1f MB trong %s", size / 1e6, (size + total_bytes) / 1e6, web)
