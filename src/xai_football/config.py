"""Đọc config.yaml và tiện ích chung (seed, đường dẫn)."""
from __future__ import annotations

import os
import random
from pathlib import Path
from typing import Any

import numpy as np
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_config(path: str | os.PathLike | None = None) -> dict[str, Any]:
    cfg_path = Path(path) if path else PROJECT_ROOT / "config.yaml"
    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    cfg["_root"] = str(PROJECT_ROOT)
    return cfg


def resolve(cfg: dict[str, Any], key_path: str) -> Path:
    """Lấy đường dẫn trong config (vd 'data.raw_dir') và trả về Path tuyệt đối."""
    node: Any = cfg
    for k in key_path.split("."):
        node = node[k]
    p = Path(node)
    if not p.is_absolute():
        p = Path(cfg["_root"]) / p
    p.mkdir(parents=True, exist_ok=True)
    return p


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    try:
        import torch

        torch.manual_seed(seed)
        torch.cuda.manual_seed_all(seed)
    except ImportError:  # pragma: no cover
        pass
