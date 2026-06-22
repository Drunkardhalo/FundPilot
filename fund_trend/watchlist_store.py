from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any

from fund_trend.fund_store import merge_fund
from fund_trend.json_store import DATA_DIR, load_json, save_json


WATCHLIST_PATH = DATA_DIR / "watchlist.json"


def load_watchlist(path: str | Path = WATCHLIST_PATH) -> list[dict[str, Any]]:
    data = load_json(path, [])
    if not isinstance(data, list):
        save_json(path, [])
        return []
    return [item for item in data if isinstance(item, dict)]


def save_watchlist(items: list[dict[str, Any]], path: str | Path = WATCHLIST_PATH) -> list[dict[str, Any]]:
    cleaned = [_normalize_item(item) for item in items if item.get("fund_code")]
    save_json(path, cleaned)
    return cleaned


def add_watch_item(items: list[dict[str, Any]], incoming: dict[str, Any]) -> list[dict[str, Any]]:
    clean = _normalize_item(incoming)
    if not clean["fund_code"]:
        raise ValueError("基金代码不能为空")
    next_items = [deepcopy(item) for item in items]
    for item in next_items:
        if item.get("fund_code") == clean["fund_code"]:
            item.update({key: value for key, value in clean.items() if value not in {None, ""}})
            return next_items
    next_items.append(clean)
    return next_items


def remove_watch_item(items: list[dict[str, Any]], fund_code: str) -> list[dict[str, Any]]:
    return [deepcopy(item) for item in items if item.get("fund_code") != fund_code]


def update_watch_status(items: list[dict[str, Any]], fund_code: str, status: str) -> list[dict[str, Any]]:
    next_items = [deepcopy(item) for item in items]
    for item in next_items:
        if item.get("fund_code") == fund_code:
            item["status"] = status
            break
    return next_items


def update_watch_notes(items: list[dict[str, Any]], fund_code: str, notes: str) -> list[dict[str, Any]]:
    next_items = [deepcopy(item) for item in items]
    for item in next_items:
        if item.get("fund_code") == fund_code:
            item["notes"] = notes
            break
    return next_items


def convert_watch_to_holding(
    items: list[dict[str, Any]], fund_pool: list[dict[str, Any]], fund_code: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    watch_item = next((item for item in items if item.get("fund_code") == fund_code), None)
    if watch_item is None:
        raise ValueError("未找到关注基金")
    fund_pool, code = merge_fund(
        fund_pool,
        {
            "name": watch_item.get("fund_name") or "待确认",
            "code": fund_code,
            "theme": watch_item.get("category") or watch_item.get("theme"),
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        },
    )
    items = update_watch_status(items, fund_code, "held")
    return items, fund_pool, code


def _normalize_item(item: dict[str, Any]) -> dict[str, Any]:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    return {
        "fund_name": str(item.get("fund_name") or item.get("name") or "待确认").strip(),
        "fund_code": str(item.get("fund_code") or item.get("code") or "").strip(),
        "category": item.get("category") or item.get("theme") or "主题待确认",
        "reason": item.get("reason") or "适合进一步观察",
        "added_at": item.get("added_at") or now,
        "status": item.get("status") or "watching",
        "notes": item.get("notes") or "",
    }
