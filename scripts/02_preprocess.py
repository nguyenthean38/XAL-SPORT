"""Bước 2: chạy pipeline tiền xử lý → data/processed/{events,possessions}.parquet + split.json."""
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve, set_seed  # noqa: E402
from xai_football.data.extract import load_raw_events  # noqa: E402
from xai_football.data.preprocess import run_preprocess  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

if __name__ == "__main__":
    cfg = load_config(sys.argv[1] if len(sys.argv) > 1 else None)
    set_seed(cfg["seed"])
    raw_dir, out_dir = resolve(cfg, "data.raw_dir"), resolve(cfg, "data.processed_dir")

    events_raw = load_raw_events(raw_dir)
    events, poss, split = run_preprocess(events_raw, cfg)

    events.to_parquet(out_dir / "events.parquet", index=False)
    poss.to_parquet(out_dir / "possessions.parquet", index=False)
    with open(out_dir / "split.json", "w", encoding="utf-8") as f:
        json.dump(split, f, indent=2)

    print("\n=== TÓM TẮT TIỀN XỬ LÝ ===")
    print(f"Sự kiện thô      : {len(events_raw):,}")
    print(f"Sự kiện sau xử lý: {len(events):,}  ({events['match_id'].nunique()} trận)")
    print(f"Possession       : {len(poss):,}  | dương (có sút): {int(poss['y'].sum()):,} "
          f"({poss['y'].mean():.1%})")
    for name in ("train", "val", "test"):
        sub = poss[poss["split"] == name]
        print(f"  {name:5s}: {len(split[name]):2d} trận, {len(sub):5,} possession, tỉ lệ dương {sub['y'].mean():.1%}")
    print(f"Lưu vào {out_dir}")
