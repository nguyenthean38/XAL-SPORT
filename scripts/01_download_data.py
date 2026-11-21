"""Bước 1: tải sự kiện StatsBomb Open Data cho các giải trong config.yaml → data/raw."""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from xai_football.config import load_config, resolve  # noqa: E402
from xai_football.data.extract import extract_events, list_matches  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

if __name__ == "__main__":
    cfg = load_config(sys.argv[1] if len(sys.argv) > 1 else None)
    raw_dir = resolve(cfg, "data.raw_dir")
    matches = list_matches(cfg["data"]["competitions"])
    events = extract_events(matches, raw_dir, use_360=cfg["data"]["use_360"], max_matches=cfg["data"]["max_matches"])
    print(f"Đã tải {len(events)} sự kiện từ {events['match_id'].nunique()} trận → {raw_dir}")
