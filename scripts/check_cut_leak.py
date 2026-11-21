"""Kiểm chứng rò rỉ nhãn qua cách cắt possession (mục 3.2 báo cáo) → outputs/leak_check.csv.

Với hai cách cắt (chỉ trước cú sút / cắt đối xứng), tính: tỉ lệ possession có hành động cuối thất bại
theo lớp, AUC-ROC của đặc trưng "hành động cuối thất bại?" và của toạ độ x cuối cùng.
Dùng: python -X utf8 scripts/check_cut_leak.py [config.yaml]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve  # noqa: E402
from xai_football.data.possessions import iter_possessions  # noqa: E402
from xai_football.data.preprocess import label_target  # noqa: E402

ON_BALL = ["Pass", "Carry", "Dribble", "Shot", "Ball Receipt*", "Miscontrol", "Dispossessed"]


def terminal_stats(events: pd.DataFrame, poss: pd.DataFrame) -> dict:
    rows = []
    for row, g in iter_possessions(events, poss):
        g = g[g["type"].isin(ON_BALL)]
        if len(g) == 0:
            rows.append(dict(y=row.y, empty=True, fail=False, last_x=np.nan))
            continue
        last = g.iloc[-1]
        fail = ((last["type"] == "Pass" and last["pass_outcome"] != "Complete")
                or last["type"] in ("Miscontrol", "Dispossessed", "Shot")
                or (last["type"] == "Dribble" and last.get("dribble_outcome") == "Incomplete")
                or (last["type"] == "Ball Receipt*" and last.get("ball_receipt_outcome") == "Incomplete"))
        lx = last["end_x"] if not np.isnan(last["end_x"]) else last["x"]
        rows.append(dict(y=row.y, empty=False, fail=bool(fail), last_x=lx))
    d = pd.DataFrame(rows)
    dd = d[~d["empty"]]
    return {
        "n_possessions": len(d), "n_empty": int(d["empty"].sum()),
        "n_empty_neg": int(d[(d.y == 0)]["empty"].sum()), "n_empty_pos": int(d[(d.y == 1)]["empty"].sum()),
        "frac_last_fail_y0": float(dd[dd.y == 0]["fail"].mean()), "frac_last_fail_y1": float(dd[dd.y == 1]["fail"].mean()),
        "auc_last_fail": float(roc_auc_score(dd.y, ~dd["fail"])), "auc_last_x": float(roc_auc_score(dd.y, dd["last_x"])),
    }


if __name__ == "__main__":
    cfg = load_config(sys.argv[1] if len(sys.argv) > 1 else None)
    proc, out = resolve(cfg, "data.processed_dir"), resolve(cfg, "outputs_dir")
    events = pd.read_parquet(proc / "events.parquet")
    poss_cur = pd.read_parquet(proc / "possessions.parquet")
    keys = poss_cur[["match_id", "possession"]]
    rows = []
    for name, sym in (("cắt trước cú sút (cũ)", False), ("cắt đối xứng", True)):
        p = label_target(events, cfg["preprocess"].get("target", "shot"), symmetric_cut=sym)
        p = p.merge(keys, on=["match_id", "possession"])  # cùng tập possession đã lọc
        r = terminal_stats(events, p)
        r["cut"] = name
        rows.append(r)
        print(f"{name}: hành động cuối thất bại y=0 {r['frac_last_fail_y0']:.3f} | y=1 {r['frac_last_fail_y1']:.3f} | "
              f"AUC(last_fail) {r['auc_last_fail']:.3f} | AUC(last_x) {r['auc_last_x']:.3f} | rỗng {r['n_empty']}")
    pd.DataFrame(rows).to_csv(out / "leak_check.csv", index=False)
    print(f"Lưu {out / 'leak_check.csv'}")
