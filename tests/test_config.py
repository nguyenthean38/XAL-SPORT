"""Kiểm thử cấu hình: config.yaml (Euro 2024) và config_wc2022.yaml (World Cup 2022, Bước 10).

Đảm bảo hai config đọc được, không ghi đè lẫn nhau (thư mục dữ liệu/kết quả khác nhau)
và tỉ lệ chia train/val/test hợp lệ.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from xai_football.config import load_config  # noqa: E402

CONFIGS = ["config.yaml", "config_wc2022.yaml"]


@pytest.fixture(params=CONFIGS)
def cfg(request):
    return load_config(ROOT / request.param)


def test_load_config_co_du_khoa(cfg):
    """Mỗi config phải có các khối chính mà các script dùng."""
    for key in ("seed", "data", "preprocess", "split", "xt", "hybrid", "outputs_dir"):
        assert key in cfg, f"thiếu khoá {key}"
    assert cfg["_root"] == str(ROOT)
    comps = cfg["data"]["competitions"]
    assert len(comps) >= 1
    for c in comps:
        assert isinstance(c["competition_id"], int) and isinstance(c["season_id"], int)


def test_split_tong_bang_1(cfg):
    s = cfg["split"]
    assert set(s) == {"train", "val", "test"}
    assert all(0 < v < 1 for v in s.values())
    assert sum(s.values()) == pytest.approx(1.0, abs=1e-9)


def test_hai_config_khong_ghi_de_nhau():
    euro = load_config(ROOT / "config.yaml")
    wc = load_config(ROOT / "config_wc2022.yaml")
    assert euro["data"]["raw_dir"] != wc["data"]["raw_dir"]
    assert euro["data"]["processed_dir"] != wc["data"]["processed_dir"]
    assert euro["outputs_dir"] != wc["outputs_dir"]
    # Giải khác nhau
    e_ids = {(c["competition_id"], c["season_id"]) for c in euro["data"]["competitions"]}
    w_ids = {(c["competition_id"], c["season_id"]) for c in wc["data"]["competitions"]}
    assert e_ids.isdisjoint(w_ids)
    assert (43, 106) in w_ids  # FIFA World Cup 2022


def test_hai_config_cung_tham_so_mo_hinh():
    """Chỉ khác giải và thư mục; seed/split/xT/hybrid phải giống nhau để so sánh công bằng."""
    euro = load_config(ROOT / "config.yaml")
    wc = load_config(ROOT / "config_wc2022.yaml")
    for key in ("seed", "split", "xt", "preprocess", "hybrid", "gnn", "explain", "vaep_lite"):
        assert euro[key] == wc[key], f"khối {key} khác nhau giữa hai config"
