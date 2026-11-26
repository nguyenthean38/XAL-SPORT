"""Bước 15: chỉ số tương tác Shapley giữa HAI cầu thủ trong một possession.

Giá trị Shapley của bước 11 trả lời "mỗi cầu thủ đóng góp bao nhiêu". Bước này trả lời "hai cầu thủ nào bổ trợ nhau":
    I_ij = Σ_{S ⊆ N∖{i,j}} |S|!·(n−|S|−2)!/(n−1)! · ( v(S∪{i,j}) − v(S∪{i}) − v(S∪{j}) + v(S) )
tính CHÍNH XÁC từ cùng bảng 2^n giá trị v(S) của bước 11 (cùng mô hình GAT, cùng hàm giá trị đã chọn trên val ở
bước 12; không huấn luyện gì). I_ij > 0: có cả hai thì xác suất dẫn đến cú sút tăng nhiều hơn tổng mức tăng của từng
người. Trọng số cạnh của GNNExplainer và giá trị SHAP theo đặc trưng của mô hình cây không cho đại lượng này ở mức
cặp cầu thủ.

Kiểm tra (không dùng để chỉnh phương pháp):
  A. Cặp có đường chuyền trực tiếp với nhau so với cặp không có: tương tác có đi theo cấu trúc chuyền bóng không?
  B. Kiểm chứng ngoài: trong possession có sút, cặp (người kiến tạo, người sút) xếp thứ mấy trong các cặp theo I_ij?
     Mô hình không thấy cú sút lẫn đường chuyền quyết định có nhãn kiến tạo (đặc trưng bị cắt trước cú sút), nên
     đây là thông tin nằm ngoài đầu vào. Mốc so sánh: xếp hạng ngẫu nhiên.
  C. Cộng I_ij qua các possession thành điểm cặp cả giải.

Dùng: python -X utf8 scripts/15_shapley_interaction.py [config.yaml] [--source-config config.yaml]
Đầu ra (outputs/shapley/): interaction_pairs.parquet, interaction_summary.csv, interaction_top_pairs.csv
"""
import argparse
import json
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve, set_seed  # noqa: E402
from xai_football.explain.shapley import coalition_values, interaction_from_values, shapley_from_values  # noqa: E402
from xai_football.models.gnn import load_model  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("interaction")


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default=None)
    ap.add_argument("--source-config", default=None)
    ap.add_argument("--arch", default="gat", choices=["gat", "gcn"])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--min-possessions", type=int, default=10, help="số possession chung tối thiểu của một cặp trong bảng cả giải")
    return ap.parse_args()


def load_graphs(proc: Path) -> list:
    out = []
    for s in ("train", "val", "test"):
        p = proc / "graphs" / f"{s}.pt"
        if p.exists():
            gs = torch.load(p, weights_only=False)
            for g in gs:
                g.split = s
            out.extend(gs)
    return out


def display_names(events: pd.DataFrame, raw_dir: Path) -> dict[int, str]:
    names = events.dropna(subset=["player_id"]).drop_duplicates("player_id").set_index("player_id")["player"].to_dict()
    names = {int(k): str(v) for k, v in names.items()}
    if (raw_dir / "lineups").exists():
        lu = pd.read_parquet(raw_dir / "lineups").dropna(subset=["nickname"]).drop_duplicates("player_id")
        names.update({int(k): str(v) for k, v in zip(lu.player_id, lu.nickname)})
    return names


if __name__ == "__main__":
    args = parse_args()
    cfg = load_config(args.config)
    external = args.source_config is not None
    src_cfg = load_config(args.source_config) if external else cfg
    set_seed(cfg["seed"])
    torch.set_grad_enabled(False)
    proc, out = resolve(cfg, "data.processed_dir"), resolve(cfg, "outputs_dir")
    sdir = out / "shapley"
    sel = json.loads((resolve(src_cfg, "outputs_dir") / "shapley" / "selection.json").read_text(encoding="utf-8"))["selected"]
    mode = "mean" if sel.startswith("shap_mean") else "remove"
    model, norm, _ = load_model(resolve(src_cfg, "outputs_dir") / "models" / f"{args.arch}_seed{args.seed}.pt")
    graphs = load_graphs(proc)
    log.info("%d đồ thị, hàm giá trị '%s', mô hình %s seed %d", len(graphs), mode, args.arch, args.seed)

    # ---------------- I_ij cho mọi cặp của mọi possession ----------------
    rows, marg, t0 = [], [], time.time()
    for k, g in enumerate(graphs):
        v = coalition_values(model, norm, g, mode=mode)
        phi, inter = shapley_from_values(v), interaction_from_values(v)
        pids = g.player_ids.tolist()
        n = len(pids)
        full = (1 << n) - 1
        for i in range(n):                                   # hai cách chấm KHÔNG xét mọi nhóm con, để đối chiếu với φ
            marg.append((int(g.match_id), int(g.possession), str(g.team), g.split, pids[i], float(phi[i]),
                         float(v[full] - v[full & ~(1 << i)]),      # bỏ-một-người: v(N) − v(N∖{i})
                         float(v[1 << i] - v[0]), n, float(v[full] - v[0])))   # một mình: v({i}) − v(∅)
        src, dst = g.edge_index.numpy()
        linked = {(min(int(a), int(b)), max(int(a), int(b))) for a, b in zip(src, dst) if a != b}
        for i in range(n):
            for j in range(i + 1, n):
                a, b = (i, j) if pids[i] < pids[j] else (j, i)          # player_a < player_b để gộp theo cặp
                rows.append((int(g.match_id), int(g.possession), str(g.team), g.split, pids[a], pids[b], float(inter[i, j]),
                             float(phi[a]), float(phi[b]), (i, j) in linked, n, float(g.y.view(-1)[0]), float(v[-1])))
        if (k + 1) % 1000 == 0:
            log.info("%d/%d đồ thị, %.0f s", k + 1, len(graphs), time.time() - t0)
    pairs = pd.DataFrame(rows, columns=["match_id", "possession", "team", "split", "player_a", "player_b", "interaction",
                                        "phi_a", "phi_b", "has_pass", "n_players", "y", "y_hat"])
    pairs.to_parquet(sdir / "interaction_pairs.parquet", index=False)
    marg = pd.DataFrame(marg, columns=["match_id", "possession", "team", "split", "player_id", "phi", "leave_one_out", "solo",
                                       "n_players", "y_hat_minus_base"])
    marg.to_parquet(sdir / "player_marginals.parquet", index=False)
    ev_set = pairs if external else pairs[pairs.split == "test"]
    ev_name = "mọi trận (giải ngoài)" if external else "test"

    # ---------------- A. cặp có đường chuyền so với cặp không có ----------------
    summ = []
    for name, d in (("cặp có đường chuyền trực tiếp", ev_set[ev_set.has_pass]), ("cặp không có đường chuyền trực tiếp", ev_set[~ev_set.has_pass]),
                    ("mọi cặp", ev_set)):
        summ.append({"group": name, "subset": ev_name, "n_pairs": len(d), "mean_interaction": d.interaction.mean(),
                     "mean_abs_interaction": d.interaction.abs().mean(), "share_positive": float((d.interaction > 0).mean())})
    # độ lớn so với giá trị Shapley của từng người (trò chơi cách xa cộng tính bao nhiêu)
    per_player_phi = float(np.mean(np.abs(np.concatenate([ev_set.phi_a.to_numpy(), ev_set.phi_b.to_numpy()]))))
    summ.append({"group": "|φ| trung bình của một cầu thủ (để so độ lớn)", "subset": ev_name, "n_pairs": len(ev_set),
                 "mean_interaction": np.nan, "mean_abs_interaction": per_player_phi, "share_positive": np.nan})

    # ---------------- B. cặp (kiến tạo, sút) xếp thứ mấy? ----------------
    events = pd.read_parquet(proc / "events.parquet")
    shots = events[(events["type"] == "Shot") & (events["team"] == events["possession_team"])].sort_values("index")
    first = shots.groupby(["match_id", "possession"]).head(1)
    passer = events[["id", "player_id"]].rename(columns={"id": "shot_key_pass_id", "player_id": "assister"})
    first = first.merge(passer, on="shot_key_pass_id", how="inner")[["match_id", "possession", "player_id", "assister"]]
    first = first.rename(columns={"player_id": "shooter"}).dropna()
    first["pa"] = np.minimum(first.shooter, first.assister).astype("int64")
    first["pb"] = np.maximum(first.shooter, first.assister).astype("int64")
    d = ev_set.merge(first[["match_id", "possession", "pa", "pb"]], on=["match_id", "possession"], how="inner")
    d["is_key"] = (d.player_a == d.pa) & (d.player_b == d.pb)
    has_key = d.groupby(["match_id", "possession"])["is_key"].transform("any")
    d = d[has_key & (d.n_players >= 3)].copy()              # cần ít nhất 3 cặp để việc xếp hạng có nghĩa
    d["rank"] = d.groupby(["match_id", "possession"])["interaction"].rank(ascending=False, method="average")
    d["n_pairs"] = d.groupby(["match_id", "possession"])["interaction"].transform("size")
    key = d[d.is_key]
    pct = 1 - (key["rank"] - 1) / (key["n_pairs"] - 1)       # 1 = cặp có tương tác lớn nhất; ngẫu nhiên → 0.5
    rng = np.random.default_rng(cfg["seed"])
    boot = [pct.sample(len(pct), replace=True, random_state=int(rng.integers(1 << 31))).mean() for _ in range(2000)] if len(pct) else [np.nan]
    other = d[~d.is_key]
    summ += [{"group": "cặp (kiến tạo, sút): phân vị xếp hạng trung bình trong possession (ngẫu nhiên = 0.5)", "subset": ev_name,
              "n_pairs": len(key), "mean_interaction": float(pct.mean()), "mean_abs_interaction": float(np.percentile(boot, 2.5)),
              "share_positive": float(np.percentile(boot, 97.5))},
             {"group": "cặp (kiến tạo, sút): tỉ lệ là cặp có tương tác lớn nhất (ngẫu nhiên = trung bình 1 / số cặp)", "subset": ev_name,
              "n_pairs": len(key), "mean_interaction": float((key["rank"] <= 1).mean()),
              "mean_abs_interaction": float((1 / key["n_pairs"]).mean()), "share_positive": np.nan},
             {"group": "cặp (kiến tạo, sút): tương tác trung bình", "subset": ev_name, "n_pairs": len(key),
              "mean_interaction": key.interaction.mean(), "mean_abs_interaction": key.interaction.abs().mean(),
              "share_positive": float((key.interaction > 0).mean())},
             {"group": "các cặp khác trong cùng possession: tương tác trung bình", "subset": ev_name, "n_pairs": len(other),
              "mean_interaction": other.interaction.mean(), "mean_abs_interaction": other.interaction.abs().mean(),
              "share_positive": float((other.interaction > 0).mean())}]
    # ---------------- tính cộng đủ của ba cách chấm một cầu thủ ----------------
    mg = marg if external else marg[marg.split == "test"]
    tot = mg.groupby(["match_id", "possession"]).agg(phi=("phi", "sum"), loo=("leave_one_out", "sum"), solo=("solo", "sum"),
                                                     target=("y_hat_minus_base", "first"))
    for col, name in (("phi", "Shapley"), ("loo", "bỏ-một-người v(N) − v(N∖i)"), ("solo", "một mình v({i}) − v(∅)")):
        summ.append({"group": f"tổng điểm các cầu thủ / (ŷ − v(∅)), gộp mọi possession: {name}", "subset": ev_name,
                     "n_pairs": len(tot), "mean_interaction": float(tot[col].sum() / tot.target.sum()),
                     "mean_abs_interaction": float((tot[col] - tot.target).abs().mean()), "share_positive": np.nan})
    summ = pd.DataFrame(summ)
    summ.to_csv(sdir / "interaction_summary.csv", index=False)

    # ---------------- C. điểm cặp cả giải ----------------
    names = display_names(events, resolve(cfg, "data.raw_dir"))
    season = (pairs.groupby(["team", "player_a", "player_b"])
              .agg(interaction_sum=("interaction", "sum"), interaction_mean=("interaction", "mean"),
                   n_possessions=("possession", "size"), n_matches=("match_id", "nunique"),
                   share_with_pass=("has_pass", "mean")).reset_index())
    season = season[season.n_possessions >= args.min_possessions]
    season["name_a"] = season.player_a.map(names)
    season["name_b"] = season.player_b.map(names)
    season = season.sort_values("interaction_sum", ascending=False)
    season.head(args.top).to_csv(sdir / "interaction_top_pairs.csv", index=False)
    season.tail(args.top).iloc[::-1].to_csv(sdir / "interaction_bottom_pairs.csv", index=False)
    cols_show = ["team", "name_a", "name_b", "interaction_sum", "interaction_mean", "n_possessions", "n_matches", "share_with_pass"]
    print(f"\n{args.top} cặp có tổng tương tác ÂM nhất (thay thế nhau):")
    print(season[cols_show].tail(args.top).iloc[::-1].to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    print(f"\n=== Tương tác Shapley giữa hai cầu thủ ({ev_name}) ===")
    print(summ.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print(f"\nTop {args.top} cặp theo tổng tương tác cả giải (≥ {args.min_possessions} possession chung):")
    print(season[["team", "name_a", "name_b", "interaction_sum", "interaction_mean", "n_possessions", "n_matches", "share_with_pass"]]
          .head(args.top).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print(f"\nKết quả lưu tại {sdir}")
