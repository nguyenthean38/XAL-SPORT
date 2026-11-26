"""Bước 1 – Trích xuất sự kiện thô từ StatsBomb Open Data.

Hàm chính: ``extract_events`` (tải + lưu cache parquet theo trận) và
``load_raw_events`` (đọc lại cache).  Dữ liệu 360 (freeze-frame) tải tuỳ chọn.
"""
from __future__ import annotations

import json
import logging
import warnings
from pathlib import Path
from typing import Iterable

import pandas as pd
from tqdm import tqdm

warnings.filterwarnings("ignore", message=".*credentials were not supplied.*")

log = logging.getLogger(__name__)

# Các cột cần giữ lại từ sự kiện thô (các cột khác bị bỏ để nhẹ file).
EVENT_COLUMNS = [
    "id", "index", "match_id", "period", "timestamp", "minute", "second",
    "possession", "possession_team", "possession_team_id",
    "team", "team_id", "player", "player_id", "position",
    "type", "play_pattern", "duration", "location", "under_pressure",
    "pass_end_location", "pass_recipient", "pass_recipient_id", "pass_outcome",
    "pass_length", "pass_angle", "pass_height", "pass_type", "pass_cross",
    "pass_through_ball", "pass_switch", "pass_shot_assist", "pass_goal_assist",
    "pass_assisted_shot_id",
    "carry_end_location",
    "shot_outcome", "shot_statsbomb_xg", "shot_type", "shot_key_pass_id",
    "shot_end_location", "shot_body_part",
    "dribble_outcome", "duel_outcome", "interception_outcome",
    "ball_receipt_outcome", "related_events",
]


def list_matches(competitions: Iterable[dict]) -> pd.DataFrame:
    """Trả về bảng trận đấu cho các giải được cấu hình."""
    from statsbombpy import sb

    frames = []
    for comp in competitions:
        m = sb.matches(competition_id=comp["competition_id"], season_id=comp["season_id"])
        m["competition_label"] = comp.get("name", comp["competition_id"])
        frames.append(m)
    matches = pd.concat(frames, ignore_index=True)
    return matches.sort_values(["competition_id", "season_id", "match_date", "match_id"]).reset_index(drop=True)


def _fetch_one_match(match_id: int, use_360: bool) -> tuple[pd.DataFrame, pd.DataFrame | None, dict]:
    from statsbombpy import sb

    ev = sb.events(match_id=match_id)
    keep = [c for c in EVENT_COLUMNS if c in ev.columns]
    ev = ev[keep].copy()
    # Cột thiếu trong một số trận (vd không có pass_switch) → thêm NaN để schema đồng nhất
    for c in EVENT_COLUMNS:
        if c not in ev.columns:
            ev[c] = None
    ev = ev[EVENT_COLUMNS]
    # Chuyển list/dict thành chuỗi JSON để lưu parquet an toàn
    for c in ("location", "pass_end_location", "carry_end_location", "shot_end_location", "related_events"):
        ev[c] = ev[c].apply(lambda v: json.dumps(v) if isinstance(v, (list, tuple)) else None)

    frames = None
    if use_360:
        try:
            frames = sb.frames(match_id=match_id, fmt="dataframe")
            frames["location"] = frames["location"].apply(json.dumps)
            frames["visible_area"] = frames["visible_area"].apply(json.dumps)
        except Exception as exc:  # trận không có 360
            log.warning("Không tải được 360 cho trận %s: %s", match_id, exc)

    lineups = sb.lineups(match_id=match_id)
    lineup_rows = []
    for team, df in lineups.items():
        for _, r in df.iterrows():
            lineup_rows.append({
                "match_id": match_id, "team": team, "player_id": r["player_id"],
                "player": r["player_name"], "nickname": r.get("player_nickname"),
                "jersey": r.get("jersey_number"), "positions": json.dumps(r.get("positions", [])),
            })
    return ev, frames, {"lineups": lineup_rows}


def extract_events(
    matches: pd.DataFrame,
    raw_dir: Path,
    use_360: bool = False,
    max_matches: int | None = None,
    force: bool = False,
) -> pd.DataFrame:
    """Tải sự kiện cho từng trận và lưu ``raw_dir/events/<match_id>.parquet``.

    Trả về DataFrame gộp toàn bộ sự kiện (đã sắp xếp theo trận, hiệp, thời gian).
    """
    raw_dir = Path(raw_dir)
    ev_dir = raw_dir / "events"
    fr_dir = raw_dir / "frames360"
    lu_dir = raw_dir / "lineups"
    for d in (ev_dir, fr_dir, lu_dir):
        d.mkdir(parents=True, exist_ok=True)

    if max_matches:
        matches = matches.head(max_matches)
    matches.to_parquet(raw_dir / "matches.parquet", index=False)

    all_events = []
    for match_id in tqdm(matches["match_id"].tolist(), desc="Tải sự kiện StatsBomb"):
        ev_path = ev_dir / f"{match_id}.parquet"
        if ev_path.exists() and not force:
            all_events.append(pd.read_parquet(ev_path))
            continue
        ev, frames, extra = _fetch_one_match(int(match_id), use_360)
        ev.to_parquet(ev_path, index=False)
        if frames is not None:
            frames.to_parquet(fr_dir / f"{match_id}.parquet", index=False)
        pd.DataFrame(extra["lineups"]).to_parquet(lu_dir / f"{match_id}.parquet", index=False)
        all_events.append(ev)

    events = pd.concat(all_events, ignore_index=True)
    events = events.sort_values(["match_id", "period", "timestamp", "index"]).reset_index(drop=True)
    log.info("Đã trích xuất %d sự kiện từ %d trận", len(events), events["match_id"].nunique())
    return events


def load_raw_events(raw_dir: Path) -> pd.DataFrame:
    files = sorted((Path(raw_dir) / "events").glob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"Chưa có dữ liệu thô trong {raw_dir}. Chạy scripts/01_download_data.py trước.")
    events = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    return events.sort_values(["match_id", "period", "timestamp", "index"]).reset_index(drop=True)


def load_lineups(raw_dir: Path) -> pd.DataFrame:
    files = sorted((Path(raw_dir) / "lineups").glob("*.parquet"))
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)


def load_frames360(raw_dir: Path) -> pd.DataFrame | None:
    files = sorted((Path(raw_dir) / "frames360").glob("*.parquet"))
    if not files:
        return None
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
