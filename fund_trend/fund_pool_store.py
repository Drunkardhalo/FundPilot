from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from fund_trend.json_store import DATA_DIR, load_json, save_json


FUND_POOL_PATH = DATA_DIR / "fund_pool.json"


def load_fund_pool(path: str | Path = FUND_POOL_PATH) -> list[dict[str, Any]]:
    data = load_json(path, [])
    if not isinstance(data, list):
        save_json(path, [])
        return []
    return [deepcopy(item) for item in data if isinstance(item, dict)]


def save_fund_pool(pool: list[dict[str, Any]], path: str | Path = FUND_POOL_PATH) -> list[dict[str, Any]]:
    clean = [deepcopy(item) for item in pool if isinstance(item, dict) and item.get("code")]
    save_json(path, clean)
    return clean
