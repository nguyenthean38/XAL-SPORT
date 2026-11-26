"""Bước 2 – Tiền xử lý sự kiện.

Pipeline:  normalize_coordinates → handle_missing_values → label_target → split_by_match.
Tất cả hàm nhận/trả DataFrame thuần, không phụ thuộc thư viện ngoài pandas/numpy
để dễ kiểm thử.
"""
from __future__ import annotations

import json
import logging

import numpy as np
import pandas as pd

log = logging.getLogger(__name__)

PITCH_LENGTH = 120.0
PITCH_WIDTH = 80.0

# Các loại sự kiện "hành động với bóng" dùng để xây đồ thị / baseline
ON_BALL_TYPES = {"Pass", "Carry", "Shot", "Dribble", "Ball Receipt*", "Ball Recovery",
                 "Interception", "Clearance", "Miscontrol", "Dispossessed"}


# --------------------------------------------------------------------------- #
# 2.1 Chuẩn hoá toạ độ
# --------------------------------------------------------------------------- #
def _parse_xy(value) -> tuple[float, float]:
    """Chuyển chuỗi JSON / list thành (x, y); trả (nan, nan) nếu thiếu."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return (np.nan, np.nan)
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return (np.nan, np.nan)
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        return (float(value[0]), float(value[1]))
    return (np.nan, np.nan)


def normalize_coordinates(
    events: pd.DataFrame,
    pitch_length: float = PITCH_LENGTH,
    pitch_width: float = PITCH_WIDTH,
) -> pd.DataFrame:
    """Tách toạ độ thành cột số và chuẩn hoá về [0, 1].

    StatsBomb đã quy ước mọi đội tấn công từ trái sang phải (x tăng về phía khung
    thành đối phương) nên không cần lật sân theo đội.  Dữ liệu 360 freeze-frame
    dùng cùng hệ 120x80 nhưng toạ độ là float không làm tròn – hàm này áp dụng
    được cho cả hai (chỉ cần cột ``location``).

    Tạo các cột: x, y, end_x, end_y (đã chuẩn hoá), cùng *_raw giữ đơn vị gốc.
    """
    df = events.copy()
    xy = np.array([_parse_xy(v) for v in df["location"]], dtype=float)
    df["x_raw"], df["y_raw"] = xy[:, 0], xy[:, 1]

    # end location phụ thuộc loại sự kiện
    end = np.full((len(df), 2), np.nan)
    for col, mask in (
        ("pass_end_location", df["type"] == "Pass"),
        ("carry_end_location", df["type"] == "Carry"),
        ("shot_end_location", df["type"] == "Shot"),
    ):
        if col in df.columns:
            idx = np.where(mask.to_numpy())[0]
            if len(idx):
                end[idx] = np.array([_parse_xy(v) for v in df[col].iloc[idx]], dtype=float)[:, :2]
    df["end_x_raw"], df["end_y_raw"] = end[:, 0], end[:, 1]

    # Kẹp giá trị về trong sân (một số sự kiện ghi 120.1 hoặc -0.2)
    for c in ("x_raw", "end_x_raw"):
        df[c] = df[c].clip(0, pitch_length)
    for c in ("y_raw", "end_y_raw"):
        df[c] = df[c].clip(0, pitch_width)

    df["x"] = df["x_raw"] / pitch_length
    df["y"] = df["y_raw"] / pitch_width
    df["end_x"] = df["end_x_raw"] / pitch_length
    df["end_y"] = df["end_y_raw"] / pitch_width

    # Đặc trưng hình học hữu ích: khoảng cách & góc tới khung thành (goal tại (1, 0.5))
    gx, gy = 1.0, 0.5
    df["dist_goal"] = np.sqrt((df["x"] - gx) ** 2 + ((df["y"] - gy) * pitch_width / pitch_length) ** 2)
    df["angle_goal"] = np.arctan2((df["y"] - gy) * pitch_width, (gx - df["x"]) * pitch_length)
    return df


# --------------------------------------------------------------------------- #
# 2.2 Xử lý giá trị thiếu
# --------------------------------------------------------------------------- #
def handle_missing_values(events: pd.DataFrame) -> pd.DataFrame:
    """Chuẩn hoá giá trị thiếu theo ngữ nghĩa StatsBomb.

    * ``pass_outcome`` NaN nghĩa là chuyền thành công → gán "Complete".
    * ``shot_outcome``/``dribble_outcome`` NaN → "Unknown".
    * Toạ độ kết thúc thiếu của Pass/Carry → lấy toạ độ sự kiện kế tiếp cùng
      possession (nếu có), nếu vẫn thiếu thì dùng toạ độ bắt đầu.
    * Sự kiện không có toạ độ bắt đầu mà thuộc loại on-ball → loại bỏ.
    * Các cột cờ boolean (under_pressure, pass_cross, ...) NaN → False.
    * ``duration`` NaN → 0.
    """
    df = events.copy()
    n0 = len(df)

    df["pass_outcome"] = df["pass_outcome"].where(df["type"] != "Pass", df["pass_outcome"].fillna("Complete"))
    for c in ("shot_outcome", "dribble_outcome", "duel_outcome", "interception_outcome", "ball_receipt_outcome"):
        if c in df.columns:
            df[c] = df[c].fillna("Unknown") if c != "ball_receipt_outcome" else df[c].fillna("Complete")

    bool_cols = [c for c in ("under_pressure", "pass_cross", "pass_through_ball", "pass_switch",
                             "pass_shot_assist", "pass_goal_assist") if c in df.columns]
    for c in bool_cols:
        df[c] = df[c].map(lambda v: bool(v) if isinstance(v, (bool, np.bool_)) else False)

    df["duration"] = pd.to_numeric(df["duration"], errors="coerce").fillna(0.0)
    df["shot_statsbomb_xg"] = pd.to_numeric(df["shot_statsbomb_xg"], errors="coerce").fillna(0.0)
    df["pass_length"] = pd.to_numeric(df["pass_length"], errors="coerce")
    df["pass_angle"] = pd.to_numeric(df["pass_angle"], errors="coerce")

    # Toạ độ kết thúc thiếu → toạ độ sự kiện kế tiếp trong cùng possession
    df = df.sort_values(["match_id", "period", "timestamp", "index"]).reset_index(drop=True)
    same_poss_next = (df["match_id"] == df["match_id"].shift(-1)) & (df["possession"] == df["possession"].shift(-1))
    next_x, next_y = df["x"].shift(-1), df["y"].shift(-1)
    needs_end = df["type"].isin(["Pass", "Carry"]) & df["end_x"].isna()
    fill_mask = needs_end & same_poss_next
    df.loc[fill_mask, "end_x"] = next_x[fill_mask]
    df.loc[fill_mask, "end_y"] = next_y[fill_mask]
    still = needs_end & df["end_x"].isna()
    df.loc[still, "end_x"] = df.loc[still, "x"]
    df.loc[still, "end_y"] = df.loc[still, "y"]
    df["end_x_raw"] = df["end_x"] * PITCH_LENGTH
    df["end_y_raw"] = df["end_y"] * PITCH_WIDTH

    # Pass length/angle thiếu → tính lại từ toạ độ
    dx = (df["end_x"] - df["x"]) * PITCH_LENGTH
    dy = (df["end_y"] - df["y"]) * PITCH_WIDTH
    df["pass_length"] = df["pass_length"].fillna(np.sqrt(dx**2 + dy**2))
    df["pass_angle"] = df["pass_angle"].fillna(np.arctan2(dy, dx))

    # Loại sự kiện on-ball không có toạ độ
    drop = df["type"].isin(ON_BALL_TYPES) & df["x"].isna()
    df = df[~drop].reset_index(drop=True)

    # Cầu thủ thiếu tên nhưng có id (hoặc ngược lại)
    df["player_id"] = pd.to_numeric(df["player_id"], errors="coerce")
    df["pass_recipient_id"] = pd.to_numeric(df["pass_recipient_id"], errors="coerce")

    log.info("handle_missing_values: %d → %d sự kiện (loại %d không có toạ độ)", n0, len(df), int(drop.sum()))
    return df


# --------------------------------------------------------------------------- #
# 2.3 Gắn nhãn mục tiêu cho possession
# --------------------------------------------------------------------------- #
def label_target(events: pd.DataFrame, target: str = "shot", symmetric_cut: bool = True) -> pd.DataFrame:
    """Tạo bảng possession với nhãn ``y``.

    Mỗi possession = (match_id, possession).  Nhãn:
      * target="shot": y=1 nếu đội giữ bóng có ít nhất 1 cú sút trong possession.
      * target="goal": y=1 nếu có bàn thắng.
    Ngoài ra trả về ``first_shot_index`` (index sự kiện của cú sút đầu tiên) và
    ``cut_index`` – **cận trên (loại trừ) của index sự kiện được dùng làm đặc trưng**:

    * ``symmetric_cut=False``: cắt ngay trước cú sút (possession không sút giữ nguyên).
      Cách này làm lộ nhãn gián tiếp: possession không sút hầu như luôn kết thúc bằng một
      hành động THẤT BẠI (chuyền hỏng, mất bóng…), còn possession có sút được cắt ngay sau
      một hành động THÀNH CÔNG – chỉ riêng "hành động cuối có thất bại không" đã cho AUC ≈ 0.9.
    * ``symmetric_cut=True`` (mặc định): với CẢ HAI lớp, bỏ cú sút và mọi hành động thất bại
      ở cuối, giữ đến hành động thành công cuối cùng (chuyền thành công, carry, rê bóng/nhận
      bóng thành công). Hai lớp đều kết thúc bằng hành động thành công → mô hình phải dựa
      vào vị trí/cấu trúc, không dựa vào "cách possession kết thúc".
    """
    if target not in ("shot", "goal"):
        raise ValueError("target phải là 'shot' hoặc 'goal'")

    df = events
    is_shot = (df["type"] == "Shot") & (df["team"] == df["possession_team"])
    is_goal = is_shot & (df["shot_outcome"] == "Goal")
    own = df["team"] == df["possession_team"]
    tmp = df.assign(_shot=is_shot, _goal=is_goal,
                    _own=own, _own_pass=own & (df["type"] == "Pass"),
                    _shot_idx=np.where(is_shot, df["index"], np.nan),
                    _xg=np.where(is_shot, df["shot_statsbomb_xg"], 0.0))
    g = tmp.groupby(["match_id", "possession"], sort=True)
    poss = g.agg(
        team=("possession_team", "first"),
        team_id=("possession_team_id", "first"),
        period=("period", "first"),
        start_minute=("minute", "min"),
        n_events=("_own", "sum"),          # chỉ đếm sự kiện của đội giữ bóng
        n_passes=("_own_pass", "sum"),
        has_shot=("_shot", "any"),
        has_goal=("_goal", "any"),
        first_shot_index=("_shot_idx", "min"),
        sum_xg=("_xg", "sum"),
        play_pattern=("play_pattern", "first"),
    ).reset_index()
    poss["y"] = (poss["has_shot"] if target == "shot" else poss["has_goal"]).astype(int)

    # ----- cut_index -----
    if symmetric_cut:
        fs = tmp.merge(poss[["match_id", "possession", "first_shot_index"]], on=["match_id", "possession"], how="left")
        before_shot = (fs["first_shot_index"].isna() | (fs["index"] < fs["first_shot_index"])).to_numpy()
        succ = own.to_numpy() & before_shot & (
            ((df["type"] == "Pass") & (df["pass_outcome"] == "Complete"))
            | (df["type"] == "Carry")
            | ((df["type"] == "Dribble") & (df["dribble_outcome"] == "Complete"))
            | ((df["type"] == "Ball Receipt*") & (df["ball_receipt_outcome"] == "Complete"))
        ).to_numpy()
        last_ok = (tmp.assign(_ok_idx=np.where(succ, df["index"], np.nan))
                   .groupby(["match_id", "possession"], sort=True)["_ok_idx"].max())
        poss = poss.merge(last_ok.rename("_last_ok").reset_index(), on=["match_id", "possession"], how="left")
        # không có hành động thành công nào → cut_index = index nhỏ nhất (possession rỗng, sẽ bị bỏ ở bước đồ thị)
        min_idx = g["index"].min().rename("_min_idx").reset_index()
        poss = poss.merge(min_idx, on=["match_id", "possession"], how="left")
        poss["cut_index"] = np.where(poss["_last_ok"].notna(), poss["_last_ok"] + 1, poss["_min_idx"]).astype(float)
        poss = poss.drop(columns=["_last_ok", "_min_idx"])
    else:
        poss["cut_index"] = poss["first_shot_index"].fillna(np.inf)
    log.info("label_target(%s, symmetric_cut=%s): %d possession, tỉ lệ dương %.3f",
             target, symmetric_cut, len(poss), poss["y"].mean())
    return poss


# --------------------------------------------------------------------------- #
# 2.4 Chia tập theo trận
# --------------------------------------------------------------------------- #
def split_by_match(
    match_ids: list[int] | np.ndarray | pd.Series,
    train: float = 0.7,
    val: float = 0.15,
    test: float = 0.15,
    seed: int = 42,
) -> dict[str, list[int]]:
    """Chia danh sách trận thành train/val/test (không trộn possession giữa các trận).

    Chia theo trận đảm bảo mô hình không "nhìn thấy" possession cùng trận khi
    kiểm tra (data leakage theo thời gian/đội hình).
    """
    if abs(train + val + test - 1.0) > 1e-6:
        raise ValueError("train + val + test phải bằng 1")
    ids = np.array(sorted(set(int(m) for m in match_ids)))
    rng = np.random.default_rng(seed)
    rng.shuffle(ids)
    n = len(ids)
    n_train = int(round(n * train))
    n_val = int(round(n * val))
    if n >= 3:
        n_train = max(1, min(n_train, n - 2))
        n_val = max(1, min(n_val, n - n_train - 1))
    split = {
        "train": ids[:n_train].tolist(),
        "val": ids[n_train:n_train + n_val].tolist(),
        "test": ids[n_train + n_val:].tolist(),
    }
    log.info("split_by_match: train=%d val=%d test=%d trận", *(len(v) for v in split.values()))
    return split


def attach_split(poss: pd.DataFrame, split: dict[str, list[int]]) -> pd.DataFrame:
    m = {mid: name for name, ids in split.items() for mid in ids}
    out = poss.copy()
    out["split"] = out["match_id"].map(m)
    return out


# --------------------------------------------------------------------------- #
# Pipeline gộp
# --------------------------------------------------------------------------- #
SHOOTOUT_PERIOD = 5


def drop_shootout(events: pd.DataFrame) -> pd.DataFrame:
    """Bỏ loạt sút luân lưu (StatsBomb: ``period == 5``).

    Mỗi quả luân lưu là một sự kiện Shot có xG ≈ 0.78 nhưng không thuộc pha bóng nào của trận đấu. Nếu giữ lại,
    chúng cộng vào xG + xA và xGChain của người sút, vào xác suất sút/ghi bàn của ô chấm phạt đền trong xT,
    vào nhãn huấn luyện của VAEP-lite, và kéo dài số phút thi đấu ước lượng tới phút 120.
    Phạt đền trong thời gian thi đấu (period 1–4) vẫn được giữ.
    """
    keep = events["period"] != SHOOTOUT_PERIOD
    if not keep.all():
        log.info("drop_shootout: bỏ %d sự kiện luân lưu (%d cú sút) ở %d trận", int((~keep).sum()),
                 int(((~keep) & (events["type"] == "Shot")).sum()), events.loc[~keep, "match_id"].nunique())
    return events[keep].reset_index(drop=True)


def run_preprocess(events_raw: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    p = cfg["preprocess"]
    if bool(p.get("drop_shootout", True)):
        events_raw = drop_shootout(events_raw)
    ev = normalize_coordinates(events_raw, p["pitch_length"], p["pitch_width"])
    ev = handle_missing_values(ev)
    poss = label_target(ev, p.get("target", "shot"), bool(p.get("symmetric_cut", True)))
    poss = poss[(poss["n_events"] >= p["min_events_per_possession"]) &
                (poss["n_passes"] >= p["min_passes_per_possession"])].reset_index(drop=True)
    split = split_by_match(poss["match_id"].unique(), cfg["split"]["train"], cfg["split"]["val"],
                           cfg["split"]["test"], cfg["seed"])
    poss = attach_split(poss, split)
    return ev, poss, split
