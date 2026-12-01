"""Bước 21: nếu đồ thị possession GIỮ lại thông tin bị mất khi gộp (từng đường chuyền riêng, thứ tự thời gian) thì kết quả
có đổi không?

Bước 20 đo mức mất thông tin. Bước này thử trực tiếp: dựng lại đồ thị theo bốn biến thể giữ thêm thông tin (xem
``graphs/sequence_variants.py``), huấn luyện GAT với CÙNG kiến trúc, CÙNG siêu tham số, CÙNG seed, CÙNG hàm huấn luyện của
bước 07 (nạp trực tiếp ``train_model`` từ 07_train_gnn.py), rồi so với GAT trên đồ thị gộp:

  (1) dự đoán: AUC-ROC / AUC-PR trên Euro 2024 test và trên toàn bộ World Cup 2022, hiệu ghép cặp có khoảng tin cậy
      bootstrap theo trận; tách theo số đường chuyền của possession (nơi bước 20 thấy GAT thua VAEP-lite nhiều nhất);
  (2) lời giải thích: giá trị Shapley của cầu thủ tính trên mô hình mới có khác mô hình cũ không, đặt cạnh mức khác
      nhau giữa hai seed của cùng mô hình cũ (bước 16) làm mốc.

Các giai đoạn (mỗi giai đoạn một lần gọi, để mỗi lần chạy dưới 10 phút):
  --stage build [--variant end]                  dựng đồ thị các biến thể (hoặc một biến thể) cho Euro 2024 và World Cup 2022
  --stage train --variant seq --seed 42          huấn luyện một (biến thể, seed); bỏ qua nếu checkpoint đã có
                --variant agg --seed 42          đối chứng: huấn luyện lại bản gộp, phải ra đúng dự đoán đã lưu ở bước 07
  --stage eval                                   bảng so sánh dự đoán + chọn biến thể trên val
  --stage shapley [--variant seq] [--dataset euro|wc]   Shapley (hàm giá trị ``mean``) trên một biến thể, seed 42
                                                 (mặc định: biến thể có AUC-PR cao nhất trên val)
  --stage agree                                  so Shapley của các mô hình mới với mô hình cũ; điểm dồn vào ai

KHÔNG ghi đè gì của các bước trước: checkpoint mới tên ``gat_<biến thể>_seed<S>.pt``, đồ thị mới ở ``graphs_<biến thể>/``.
Đầu ra: outputs/sequence/
"""
import argparse
import importlib.util
import json
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve, set_seed  # noqa: E402
from xai_football.credit import KEY, paired_test, per_team_rho, split_half_stability, stability_difference  # noqa: E402
from xai_football.evaluation import auc_roc, average_precision, cluster_bootstrap  # noqa: E402
from xai_football.explain.shapley import graph_rows, player_match_scores, rows_to_frame, shapley_graph  # noqa: E402
from xai_football.graphs.info_loss import collapse_stats, pass_pairs  # noqa: E402
from xai_football.graphs.possession_graph import iter_possessions_fast  # noqa: E402
from xai_football.graphs.sequence_variants import VARIANT_LABELS, VARIANTS, to_variant  # noqa: E402

ALL_VARIANTS = VARIANTS
from xai_football.hybrid import mean_spearman  # noqa: E402
from xai_football.models.gnn import compute_norm, feature_dims, load_model, normalise_all, predict_graphs, save_model  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("sequence")
ROOT = Path(__file__).resolve().parents[1]
SPLITS = ("train", "val", "test")
SEEDS = (42, 43, 44)
N_BOOT = 2000
LENGTH_BINS = [(1, 2, "1–2"), (3, 5, "3–5"), (6, 10, "6–10"), (11, 10_000, "≥ 11")]
PK = ["match_id", "possession"]


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["build", "train", "eval", "shapley", "agree"])
    ap.add_argument("--variant", default=None, choices=[*VARIANTS, "agg"])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--dataset", default=None, choices=["euro", "wc"])
    return ap.parse_args()


def load_step07():
    """Nạp scripts/07_train_gnn.py như một module để dùng đúng hàm ``train_model`` của bước 07."""
    spec = importlib.util.spec_from_file_location("step07", ROOT / "scripts" / "07_train_gnn.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def graph_dir(cfg: dict, variant: str) -> Path:
    return resolve(cfg, "data.processed_dir") / ("graphs" if variant == "agg" else f"graphs_{variant}")


def load_split_graphs(cfg: dict, variant: str) -> dict:
    return {s: torch.load(graph_dir(cfg, variant) / f"{s}.pt", weights_only=False) for s in SPLITS}


def model_path(out: Path, variant: str, seed: int) -> Path:
    return out / "models" / (f"gat_aggctl_seed{seed}.pt" if variant == "agg" else f"gat_{variant}_seed{seed}.pt")


# --------------------------------------------------------------------------- #
# build
# --------------------------------------------------------------------------- #
def stage_build(cfgs: dict, only: str | None = None) -> None:
    """Dựng đồ thị các biến thể (``only``: chỉ một biến thể, không đụng tới file của các biến thể khác)."""
    VARIANTS = (only,) if only else ALL_VARIANTS
    rows = []
    for name, cfg in cfgs.items():
        proc = resolve(cfg, "data.processed_dir")
        events = pd.read_parquet(proc / "events.parquet")
        poss = pd.read_parquet(proc / "possessions.parquet")
        ref = {s: torch.load(proc / "graphs" / f"{s}.pt", weights_only=False) for s in SPLITS}
        ref_by_key = {(int(g.match_id), int(g.possession)): (s, g) for s in SPLITS for g in ref[s]}
        built = {v: {s: [] for s in SPLITS} for v in VARIANTS}
        n_pass_total = 0
        for row, g in iter_possessions_fast(events, poss):
            key = (int(row.match_id), int(row.possession))
            if key not in ref_by_key:
                continue
            split, g0 = ref_by_key[key]
            n_pass = collapse_stats(pass_pairs(g))["n_passes"]
            n_pass_total += n_pass
            for v in VARIANTS:
                d = to_variant(row, g, v)
                # cùng đỉnh, cùng 18 đặc trưng đỉnh gốc, cùng u, cùng nhãn với đồ thị gộp; số cạnh = số đường chuyền
                assert d is not None and d.player_ids.tolist() == g0.player_ids.tolist(), key
                assert torch.equal(d.x[:, : g0.x.size(1)], g0.x) and torch.equal(d.u, g0.u) and torch.equal(d.y, g0.y), key
                assert d.edge_index.size(1) == n_pass, key
                d.split = split
                built[v][split].append(d)
        for v in VARIANTS:
            gdir = graph_dir(cfg, v)
            gdir.mkdir(parents=True, exist_ok=True)
            for s in SPLITS:
                assert [(int(a.match_id), int(a.possession)) for a in built[v][s]] == \
                       [(int(a.match_id), int(a.possession)) for a in ref[s]], f"{name}/{v}/{s}: thứ tự đồ thị khác bản gộp"
                torch.save(built[v][s], gdir / f"{s}.pt")
                rows.append(dict(dataset=name, variant=v, split=s, n_graphs=len(built[v][s]),
                                 mean_nodes=float(np.mean([a.x.size(0) for a in built[v][s]])),
                                 mean_edges=float(np.mean([a.edge_index.size(1) for a in built[v][s]])),
                                 mean_edges_agg=float(np.mean([a.edge_index.size(1) for a in ref[s]])),
                                 f_node=int(built[v][s][0].x.size(1)), f_edge=int(built[v][s][0].edge_attr.size(1))))
        log.info("%s: %d đồ thị mỗi biến thể, %d đường chuyền", name, len(ref_by_key), n_pass_total)
    odir = resolve(cfgs["euro"], "outputs_dir") / "sequence"
    odir.mkdir(parents=True, exist_ok=True)
    stats = pd.DataFrame(rows)
    if only and (odir / "graph_stats.csv").exists():           # giữ dòng của các biến thể đã dựng trước đó
        old = pd.read_csv(odir / "graph_stats.csv")
        stats = pd.concat([old[old.variant != only], stats], ignore_index=True)
    stats.to_csv(odir / "graph_stats.csv", index=False)
    print(stats.to_string(index=False, float_format=lambda v: f"{v:.3f}"))


# --------------------------------------------------------------------------- #
# train
# --------------------------------------------------------------------------- #
def stage_train(cfgs: dict, variant: str, seed: int) -> None:
    cfg = cfgs["euro"]
    out = resolve(cfg, "outputs_dir")
    odir = out / "sequence"
    odir.mkdir(parents=True, exist_ok=True)
    mpath, ppath = model_path(out, variant, seed), odir / f"pred_{variant}_seed{seed}.csv"
    if mpath.exists() and ppath.exists():
        log.info("Đã có %s → bỏ qua", mpath.name)
        return
    step07 = load_step07()
    gcfg = dict(cfg["gnn"])
    raw = load_split_graphs(cfg, variant)
    norm = compute_norm(raw["train"])
    data = {s: normalise_all(raw[s], norm) for s in SPLITS}
    dims = feature_dims(raw["train"])
    y_tr = np.array([g.y.item() for g in raw["train"]])
    pos_weight = float((len(y_tr) - y_tr.sum()) / y_tr.sum())
    log.info("[%s seed %d] F_node=%d F_edge=%d F_graph=%d, pos_weight=%.3f, siêu tham số = %s", variant, seed, *dims, pos_weight, gcfg)
    r = step07.train_model("gat", seed, data, dims, gcfg, pos_weight, tag=f"gat_{variant}_seed{seed}")
    save_model(r["model"], norm, mpath, threshold=r["threshold"],
               extra={"history": r["history"], "best_epoch": r["best_epoch"], "seed": seed, "variant": variant,
                      "best_val_auc_pr": r["best_val_auc_pr"], "train_time_s": r["train_time"],
                      "pos_weight": pos_weight, "train_cfg": gcfg})
    rows = []
    for s in SPLITS:
        y, p = r["preds"][s]
        rows += [dict(dataset="euro", match_id=int(g.match_id), possession=int(g.possession), split=s, y=int(yy), y_hat=float(pp))
                 for g, yy, pp in zip(raw[s], y, p)]
    wc = load_split_graphs(cfgs["wc"], variant)
    for s in SPLITS:
        p = predict_graphs(r["model"], wc[s], norm)
        rows += [dict(dataset="wc", match_id=int(g.match_id), possession=int(g.possession), split=s, y=int(g.y.item()), y_hat=float(pp))
                 for g, pp in zip(wc[s], p)]
    pd.DataFrame(rows).to_csv(ppath, index=False)
    te = pd.DataFrame(rows).query("dataset == 'euro' and split == 'test'")
    print(f"[{variant} seed {seed}] best_epoch {r['best_epoch']}, val AUC-PR {r['best_val_auc_pr']:.4f}, "
          f"test AUC-ROC {auc_roc(te.y, te.y_hat):.4f}, test AUC-PR {average_precision(te.y, te.y_hat):.4f}, "
          f"{r['train_time']:.0f} s")
    if variant == "agg":                                       # đối chứng: phải trùng dự đoán đã lưu của bước 07
        ref = pd.read_csv(out / "gnn_predictions.csv").query("model == 'gat' and seed == @seed")
        m = pd.DataFrame(rows).query("dataset == 'euro'").merge(ref, on=PK, suffixes=("", "_step07"))
        diff = float((m.y_hat - m.y_hat_step07).abs().max())
        (odir / f"repro_control_seed{seed}.json").write_text(json.dumps(
            {"n": len(m), "max_abs_diff_vs_step07": diff, "best_epoch": r["best_epoch"]}, indent=2), encoding="utf-8")
        print(f"Đối chứng: huấn luyện lại bản gộp seed {seed}, lệch lớn nhất so với ŷ đã lưu ở bước 07 = {diff:.2e} ({len(m)} possession)")


# --------------------------------------------------------------------------- #
# eval
# --------------------------------------------------------------------------- #
def load_predictions(cfgs: dict, variants: list[str]) -> dict[str, pd.DataFrame]:
    """{dataset: bảng rộng (match_id, possession, split, y, n_passes, level, vaep, <biến thể>_<seed>…)}."""
    out_e, out_w = resolve(cfgs["euro"], "outputs_dir"), resolve(cfgs["wc"], "outputs_dir")
    col = pd.read_csv(out_e / "info_loss" / "possession_collapse.csv")
    base = {"euro": col[col.dataset == "Euro 2024"], "wc": col[col.dataset == "World Cup 2022"]}
    base = {k: v[[*PK, "split", "y", "n_players", "n_passes", "n_edges", "level"]].copy() for k, v in base.items()}
    pe = pd.read_csv(out_e / "gnn_predictions.csv").query("model == 'gat'").pivot(index=PK, columns="seed", values="y_hat")
    pe.columns = [f"agg_{c}" for c in pe.columns]
    base["euro"] = base["euro"].merge(pe.reset_index(), on=PK).merge(
        pd.read_csv(out_e / "vaep_possession_scores.csv")[[*PK, "vaep_sum"]].rename(columns={"vaep_sum": "vaep"}), on=PK)
    pw = pd.read_csv(out_w / "full_test" / "predictions.csv")[[*PK, *[f"gat_{s}" for s in SEEDS], "vaep_euro"]]
    base["wc"] = base["wc"].merge(pw.rename(columns={**{f"gat_{s}": f"agg_{s}" for s in SEEDS}, "vaep_euro": "vaep"}), on=PK)
    for v in variants:
        for s in SEEDS:
            p = pd.read_csv(out_e / "sequence" / f"pred_{v}_seed{s}.csv")
            for ds in base:
                d = p[p.dataset == ds][[*PK, "y", "y_hat"]].rename(columns={"y_hat": f"{v}_{s}", "y": "y_chk"})
                n0 = len(base[ds])
                base[ds] = base[ds].merge(d, on=PK)
                assert len(base[ds]) == n0 and (base[ds].y == base[ds].y_chk).all(), f"{ds}/{v}/{s}: không khớp khoá hoặc nhãn"
                base[ds] = base[ds].drop(columns="y_chk")
    return base


def seed_mean(y, P, fn) -> float:
    return float(np.mean([fn(y, P[:, j]) for j in range(P.shape[1])]))


def compare(d: pd.DataFrame, names: list[str], label: dict, n_boot: int) -> list[dict]:
    """Mỗi biến thể: AUC trung bình qua seed, độ lệch chuẩn qua seed, hiệu so với ``agg`` kèm CI bootstrap theo trận."""
    y = d.y.to_numpy(float)
    if y.sum() < 5 or (len(y) - y.sum()) < 5:
        return []
    P = {v: d[[f"{v}_{s}" for s in SEEDS]].to_numpy(float) for v in names}
    vaep = d.vaep.to_numpy(float)

    def stat(i):
        out = []
        for v in names:
            out += [seed_mean(y[i], P[v][i], auc_roc), seed_mean(y[i], P[v][i], average_precision)]
        return out + [auc_roc(y[i], vaep[i]), average_precision(y[i], vaep[i])]
    b = cluster_bootstrap(d.match_id.to_numpy(), stat, n_boot=n_boot)
    b = b[~np.isnan(b).any(1)]
    point = np.array(stat(np.arange(len(y))))
    rows = []
    for k, v in enumerate([*names, "vaep"]):
        row = dict(**label, variant=v, label=VARIANT_LABELS.get(v, "VAEP-lite (chuỗi hành động, không phải đồ thị)"),
                   n=len(d), n_pos=int(y.sum()), n_matches=int(d.match_id.nunique()),
                   auc_roc=point[2 * k], auc_pr=point[2 * k + 1])
        if v != "vaep":
            per_seed_roc = [auc_roc(y, P[v][:, j]) for j in range(len(SEEDS))]
            per_seed_pr = [average_precision(y, P[v][:, j]) for j in range(len(SEEDS))]
            row.update(auc_roc_seed_std=float(np.std(per_seed_roc)), auc_pr_seed_std=float(np.std(per_seed_pr)),
                       auc_roc_seeds=json.dumps([round(x, 4) for x in per_seed_roc]),
                       auc_pr_seeds=json.dumps([round(x, 4) for x in per_seed_pr]))
        for j, m in enumerate(("auc_roc", "auc_pr")):
            lo, hi = np.percentile(b[:, 2 * k + j], [2.5, 97.5])
            row[f"{m}_ci_low"], row[f"{m}_ci_high"] = float(lo), float(hi)
            if v != "agg":
                dd = b[:, 2 * k + j] - b[:, j]                 # biến thể − agg trên cùng lần lấy mẫu lại
                lo, hi = np.percentile(dd, [2.5, 97.5])
                row.update({f"d_{m}": float(point[2 * k + j] - point[j]), f"d_{m}_ci_low": float(lo), f"d_{m}_ci_high": float(hi),
                            f"d_{m}_p": float(min(1.0, 2 * min((dd <= 0).mean(), (dd >= 0).mean())))})
        rows.append(row)
    return rows


def stage_eval(cfgs: dict) -> None:
    out = resolve(cfgs["euro"], "outputs_dir")
    odir = out / "sequence"
    have = [v for v in VARIANTS if all((odir / f"pred_{v}_seed{s}.csv").exists() for s in SEEDS)]
    names = ["agg", *have]
    data = load_predictions(cfgs, have)
    subsets = {"Euro 2024 (val)": data["euro"][data["euro"].split == "val"],
               "Euro 2024 (test)": data["euro"][data["euro"].split == "test"],
               "World Cup 2022 (mọi trận)": data["wc"]}
    rows, rows_len = [], []
    for name, d in subsets.items():
        rows += compare(d, names, dict(dataset=name, subset="tất cả"), N_BOOT)
        if "val" in name:
            continue
        rows += compare(d[d.level == 2], names, dict(dataset=name, subset="có cạnh bị gộp"), N_BOOT)
        rows += compare(d[d.n_passes >= 6], names, dict(dataset=name, subset="≥ 6 đường chuyền"), N_BOOT)
        for lo, hi, lab in LENGTH_BINS:
            rows_len += compare(d[(d.n_passes >= lo) & (d.n_passes <= hi)], names, dict(dataset=name, n_passes_bin=lab), 1000)
    comp, by_len = pd.DataFrame(rows), pd.DataFrame(rows_len)
    comp.to_csv(odir / "comparison.csv", index=False)
    by_len.to_csv(odir / "comparison_by_length.csv", index=False)

    # chọn biến thể để tính Shapley: AUC-PR trung bình qua seed trên VAL (không nhìn test)
    val = comp[(comp.dataset == "Euro 2024 (val)") & comp.variant.isin(have)]
    sel = str(val.loc[val.auc_pr.idxmax(), "variant"])
    ctl = sorted(odir.glob("repro_control_seed*.json"))
    info = {"selected_variant": sel, "criterion": "AUC-PR trung bình 3 seed trên Euro 2024 val",
            "val_auc_pr": {r.variant: r.auc_pr for r in comp[comp.dataset == "Euro 2024 (val)"].itertuples()},
            "variants_trained": have, "seeds": list(SEEDS), "n_boot": N_BOOT,
            "repro_control": {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in ctl}}
    for v in have:                                              # thông tin huấn luyện từ checkpoint
        ck = [torch.load(model_path(out, v, s), map_location="cpu", weights_only=False) for s in SEEDS]
        info[f"train_{v}"] = {"best_epoch": [c["best_epoch"] for c in ck], "val_auc_pr": [round(c["best_val_auc_pr"], 4) for c in ck],
                              "train_time_s": [round(c["train_time_s"]) for c in ck]}
    (odir / "selection.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")

    f3 = lambda v: f"{v:.3f}"
    show = ["dataset", "subset", "variant", "n", "auc_roc", "auc_roc_seed_std", "d_auc_roc", "d_auc_roc_ci_low", "d_auc_roc_ci_high",
            "auc_pr", "auc_pr_seed_std", "d_auc_pr", "d_auc_pr_ci_low", "d_auc_pr_ci_high"]
    print("\n=== So sánh dự đoán (hiệu = biến thể − bản gộp, CI 95% bootstrap theo trận) ===")
    print(comp[show].to_string(index=False, float_format=f3))
    print("\n=== Theo số đường chuyền ===")
    print(by_len[["dataset", "n_passes_bin", "variant", "n", "auc_roc", "d_auc_roc", "d_auc_roc_ci_low", "d_auc_roc_ci_high"]]
          .to_string(index=False, float_format=f3))
    print(f"\nBiến thể chọn trên val để tính Shapley: {sel}")


# --------------------------------------------------------------------------- #
# shapley + agree
# --------------------------------------------------------------------------- #
def selected_variant(odir: Path) -> str:
    return json.loads((odir / "selection.json").read_text(encoding="utf-8"))["selected_variant"]


def stage_shapley(cfgs: dict, dataset: str | None, seed: int, variant: str | None = None) -> None:
    torch.set_grad_enabled(False)
    out = resolve(cfgs["euro"], "outputs_dir")
    odir = out / "sequence"
    v = variant or selected_variant(odir)
    model, norm, _ = load_model(model_path(out, v, seed))
    for ds in ([dataset] if dataset else ["euro", "wc"]):
        path = odir / f"player_shapley_mean_{v}_seed{seed}_{ds}.parquet"
        if path.exists():
            log.info("Đã có %s → bỏ qua", path.name)
            continue
        graphs = load_split_graphs(cfgs[ds], v)
        rows, gap, n_sub, t0 = [], 0.0, 0.0, time.time()
        for s in SPLITS:
            for g in graphs[s]:
                g.split = s
                res = shapley_graph(model, norm, g, mode="mean")
                rows.extend(graph_rows(g, res))
                gap = max(gap, res["gap"])
                n_sub += 2.0 ** g.x.size(0)
        assert gap < 1e-5, f"vi phạm tính hiệu quả: {gap:.2e}"
        df = rows_to_frame(rows)
        df.to_parquet(path, index=False)
        # v(N) phải bằng ŷ đã lưu lúc huấn luyện
        p = pd.read_csv(odir / f"pred_{v}_seed{seed}.csv").query("dataset == @ds")[[*PK, "y_hat"]]
        m = df.drop_duplicates(PK).merge(p, on=PK, suffixes=("", "_pred"))
        info = {"variant": v, "seed": seed, "dataset": ds, "n_graphs": int(df.drop_duplicates(PK).shape[0]),
                "n_coalitions": n_sub, "max_efficiency_gap": gap,
                "max_abs_diff_vfull_vs_prediction": float((m.y_hat - m.y_hat_pred).abs().max()), "seconds": time.time() - t0}
        (odir / f"shapley_info_{v}_{ds}.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
        log.info("%s", json.dumps(info))


def agreement(a: pd.DataFrame, b: pd.DataFrame, frame: pd.DataFrame, ca: str, cb: str, eval_df: pd.DataFrame) -> dict:
    """Cùng định nghĩa với bảng đồng thuận giữa các seed của bước 16."""
    m = a.merge(b, on=["match_id", "possession", "player_id"], suffixes=("_a", "_b"))
    keys = eval_df[["match_id"]].drop_duplicates()
    m = m.merge(keys, on="match_id")
    m = m[m.n_players_a >= 3]
    rho_p, top1 = [], []
    for _, g in m.groupby(PK):
        if g.phi_a.std() > 0 and g.phi_b.std() > 0:
            rho_p.append(spearmanr(g.phi_a, g.phi_b).correlation)
        top1.append(g.player_id.iloc[int(np.argmax(g.phi_a.to_numpy()))] == g.player_id.iloc[int(np.argmax(g.phi_b.to_numpy()))])
    season = frame.groupby("player_id").agg(matches=("match_id", "nunique"), minutes=("minutes", "sum"),
                                            a=(ca, "sum"), b=(cb, "sum")).reset_index()
    season = season[season.matches >= 3]
    rho_tm, _, n_tm = mean_spearman(eval_df, ca, cb)
    u = m.drop_duplicates(PK)
    return {"possession_spearman_mean": float(np.mean(rho_p)), "possession_top1_agreement": float(np.mean(top1)),
            "n_possessions": len(top1), "possession_yhat_pearson": float(np.corrcoef(u.y_hat_a, u.y_hat_b)[0, 1]),
            "team_match_spearman_mean": rho_tm, "n_team_matches": n_tm,
            "player_match_spearman_pooled": float(spearmanr(eval_df[ca], eval_df[cb]).correlation),
            "season_p90_spearman": float(spearmanr(season.a / season.minutes, season.b / season.minutes).correlation),
            "n_players_season": len(season)}


def last_players(cfg: dict) -> pd.DataFrame:
    """(match_id, possession) → cầu thủ đang có bóng ngay trước điểm cắt, đọc từ cờ ``is_last`` của đồ thị biến thể ``end``."""
    from xai_football.graphs.sequence_variants import NODE_FEATURES_END
    j = NODE_FEATURES_END.index("is_last")
    rows = []
    for s in SPLITS:
        for g in torch.load(graph_dir(cfg, "end") / f"{s}.pt", weights_only=False):
            k = int(torch.argmax(g.x[:, j]))
            rows.append((int(g.match_id), int(g.possession), int(g.player_ids[k]) if float(g.x[k, j]) == 1.0 else -1))
    return pd.DataFrame(rows, columns=[*PK, "last_player"])


def concentration(phi: pd.DataFrame, last: pd.DataFrame, match_ids) -> dict:
    """Điểm dồn vào ai: trong possession có ≥ 3 cầu thủ, phần |φ| của người điểm cao nhất và của người chạm bóng cuối."""
    d = phi[phi.match_id.isin(match_ids) & (phi.n_players >= 3)].merge(last, on=PK)
    d = d.assign(a=d.phi.abs(), is_last=d.player_id == d.last_player)
    g = d.groupby(PK)
    tot = g.a.sum()
    ok = tot > 0
    top = (g.a.max() / tot)[ok]
    lastshare = (d[d.is_last].groupby(PK).a.sum().reindex(tot.index).fillna(0.0) / tot)[ok]
    imax = d.loc[g.phi.idxmax()]
    shot = d.drop_duplicates(PK).set_index(PK).y.reindex(tot.index)[ok] == 1
    lp = d[d.is_last]
    return {"n_possessions": int(ok.sum()), "mean_players": float(g.size()[ok].mean()),
            "mean_v_empty": float(d.drop_duplicates(PK).v_empty.mean()),
            "last_player_mean_phi_shot": float(lp[lp.y == 1].phi.mean()), "last_player_mean_phi_no_shot": float(lp[lp.y == 0].phi.mean()),
            "others_mean_phi_shot": float(d[~d.is_last & (d.y == 1)].phi.mean()),
            "others_mean_phi_no_shot": float(d[~d.is_last & (d.y == 0)].phi.mean()),
            "top1_share_of_abs_phi": float(top.mean()), "last_player_share_of_abs_phi": float(lastshare.mean()),
            "last_player_is_top1": float(imax.is_last.mean()),
            "last_player_share_shot_possessions": float(lastshare[shot].mean()),
            "last_player_share_no_shot": float(lastshare[~shot].mean()), "uniform_share": float((1.0 / g.size()[ok]).mean())}


def stage_agree(cfgs: dict, seed: int) -> None:
    out = resolve(cfgs["euro"], "outputs_dir")
    odir = out / "sequence"
    variants = [v for v in VARIANTS if all((odir / f"player_shapley_mean_{v}_seed{seed}_{ds}.parquet").exists() for ds in ("euro", "wc"))]
    rows, rows_q, rows_c = [], [], []
    for ds, cfg, name in (("euro", cfgs["euro"], "Euro 2024 (test)"), ("wc", cfgs["wc"], "World Cup 2022 (mọi trận)")):
        sdir = resolve(cfg, "outputs_dir") / "shapley"
        old = {42: pd.read_parquet(sdir / "player_shapley_mean.parquet"),
               43: pd.read_parquet(sdir / "player_shapley_mean_seed43.parquet"),
               44: pd.read_parquet(sdir / "player_shapley_mean_seed44.parquet")}
        new = {v: pd.read_parquet(odir / f"player_shapley_mean_{v}_seed{seed}_{ds}.parquet") for v in variants}
        frame = pd.read_csv(sdir / "player_match_all.csv")
        frame["player_id"] = frame["player_id"].astype("int64")
        cols = {**{f"new_{v}": d for v, d in new.items()}, **{f"old{s}": d for s, d in old.items()}}
        for c, d in cols.items():
            frame = frame.merge(player_match_scores(d, name=c).rename(columns={f"{c}_raw": c}).drop(columns=f"{c}_n_poss"), on=KEY, how="left")
            frame[c] = frame[c].fillna(0.0)
        assert np.allclose(frame["old42"], frame["shap_mean"], atol=1e-9), "điểm mô hình cũ không khớp bước 11"
        eval_df = frame[frame.split == "test"] if ds == "euro" else frame
        last = last_players(cfg)
        mids = eval_df.match_id.unique()
        rows_c.append({"dataset": name, "model": "agg", "label": VARIANT_LABELS["agg"], **concentration(old[42], last, mids)})
        # mốc: hai seed khác nhau của cùng mô hình cũ (tính lại ở đây, phải khớp bước 16)
        for a, b in ((42, 43), (42, 44), (43, 44)):
            rows.append({"dataset": name, "variant": "agg", "pair": f"đồ thị gộp seed {a} ↔ seed {b}", "kind": "mốc: chỉ đổi seed",
                         **agreement(old[a], old[b], frame, f"old{a}", f"old{b}", eval_df)})
        r_old = per_team_rho(eval_df, "old42", "xg_xa")
        for v in variants:
            c = f"new_{v}"
            # mô hình mới so với mô hình cũ (cùng seed 42)
            rows.append({"dataset": name, "variant": v, "pair": f"đồ thị gộp seed 42 ↔ biến thể {v} seed {seed}",
                         "kind": "đổi cách dựng đồ thị", **agreement(old[42], new[v], frame, "old42", c, eval_df)})
            rows_c.append({"dataset": name, "model": v, "label": VARIANT_LABELS[v], **concentration(new[v], last, mids)})
            # chất lượng điểm: tương quan với xG + xA và độ ổn định, mới so với cũ
            r_new = per_team_rho(eval_df, c, "xg_xa")
            t = paired_test(r_new, r_old)
            stab = split_half_stability(frame, ["old42", c]).set_index("column")
            sd = stability_difference(frame, c, "old42")
            rows_q.append({"dataset": name, "variant": v, "rho_xg_xa_new": float(r_new.mean()), "rho_xg_xa_old": float(r_old.mean()),
                           "n_team_matches": int(len(r_new)), "d_rho": t["diff_mean"], "d_rho_ci_low": t["ci_low"],
                           "d_rho_ci_high": t["ci_high"], "d_rho_p": t["wilcoxon_p"],
                           "stability_new": float(stab.loc[c, "rho_split_half"]), "stability_old": float(stab.loc["old42", "rho_split_half"]),
                           "d_stability": sd["diff"], "d_stability_ci_low": sd["ci_low"], "d_stability_ci_high": sd["ci_high"],
                           "d_stability_p": sd["p_boot"]})
    agree, qual, conc = pd.DataFrame(rows), pd.DataFrame(rows_q), pd.DataFrame(rows_c)
    agree.to_csv(odir / "shapley_agreement.csv", index=False)
    qual.to_csv(odir / "shapley_quality.csv", index=False)
    conc.to_csv(odir / "shapley_concentration.csv", index=False)
    f3 = lambda x: f"{x:.3f}"
    print(f"\n=== Shapley trên mô hình của các biến thể {variants} so với mô hình gộp ===")
    print(agree.drop(columns="kind").to_string(index=False, float_format=f3))
    print("\n=== Chất lượng điểm cầu thủ-trận: mới so với cũ ===")
    print(qual.to_string(index=False, float_format=f3))
    print("\n=== Điểm dồn vào ai ===")
    print(conc.drop(columns="label").to_string(index=False, float_format=f3))


if __name__ == "__main__":
    args = parse_args()
    cfgs = {"euro": load_config(str(ROOT / "config.yaml")), "wc": load_config(str(ROOT / "config_wc2022.yaml"))}
    set_seed(cfgs["euro"]["seed"])
    if args.stage == "build":
        stage_build(cfgs, None if args.variant in (None, "agg") else args.variant)
    elif args.stage == "train":
        assert args.variant, "--stage train cần --variant"
        stage_train(cfgs, args.variant, args.seed)
    elif args.stage == "eval":
        stage_eval(cfgs)
    elif args.stage == "shapley":
        stage_shapley(cfgs, args.dataset, args.seed, None if args.variant == "agg" else args.variant)
    else:
        stage_agree(cfgs, args.seed)
