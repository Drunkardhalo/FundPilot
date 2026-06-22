from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from fund_trend.json_store import DATA_DIR, load_json, save_json


DAILY_RETURNS_PATH = DATA_DIR / "daily_returns.json"


def load_daily_returns(path: str | Path = DAILY_RETURNS_PATH) -> list[dict[str, Any]]:
    data = load_json(path, [])
    if not isinstance(data, list):
        save_json(path, [])
        return []
    return [item for item in data if isinstance(item, dict)]


def save_daily_returns(items: list[dict[str, Any]], path: str | Path = DAILY_RETURNS_PATH) -> list[dict[str, Any]]:
    cleaned = [_normalize_record(item) for item in items]
    cleaned.sort(key=lambda item: item["date"])
    save_json(path, cleaned)
    return cleaned


def upsert_daily_return(items: list[dict[str, Any]], incoming: dict[str, Any], *, overwrite: bool = False) -> list[dict[str, Any]]:
    record = _normalize_record(incoming)
    next_items = [deepcopy(item) for item in items]
    for idx, item in enumerate(next_items):
        if item.get("date") == record["date"]:
            if not overwrite:
                raise ValueError("同一天已存在记录")
            next_items[idx] = record
            return next_items
    next_items.append(record)
    return next_items


def build_record_from_fund_pool(fund_pool: list[dict[str, Any]], *, notes: str = "") -> dict[str, Any]:
    total_amount = 0.0
    total_profit = 0.0
    snapshot_funds: list[dict[str, Any]] = []
    for fund in fund_pool:
        amount = _to_float(fund.get("holding_amount"))
        profit = _to_float(fund.get("holding_profit"))
        profit_rate = _to_float(fund.get("holding_return"))
        amount = amount or 0.0
        profit = profit or 0.0
        total_amount += amount
        total_profit += profit
        snapshot_funds.append(
            {
                "fund_code": fund.get("code", ""),
                "fund_name": fund.get("name", "待确认"),
                "amount": amount,
                "daily_change": _to_float(fund.get("daily_return")) or 0.0,
                "profit": profit,
                "profit_rate": profit_rate or 0.0,
            }
        )

    total_profit_rate = (total_profit / total_amount * 100) if total_amount else 0.0
    return {
        "date": date.today().isoformat(),
        "total_amount": round(total_amount, 2),
        "daily_profit": round(total_profit, 2),
        "daily_profit_rate": round(total_profit_rate, 2),
        "notes": notes,
        "snapshot_funds": snapshot_funds,
    }


def summarize_daily_returns(items: list[dict[str, Any]]) -> dict[str, Any]:
    records = sorted((_normalize_record(item) for item in items), key=lambda item: item["date"])
    recent = records[-7:]
    cumulative_profit = round(sum(_to_float(item.get("daily_profit")) or 0.0 for item in records), 2)
    average_daily_profit = round(cumulative_profit / len(records), 2) if records else 0.0
    best = max(((_to_float(item.get("daily_profit")) or 0.0) for item in records), default=0.0)
    worst = min(((_to_float(item.get("daily_profit")) or 0.0) for item in records), default=0.0)
    return {
        "recent": recent,
        "cumulative_profit": cumulative_profit,
        "average_daily_profit": average_daily_profit,
        "best_daily_profit": round(best, 2),
        "worst_daily_profit": round(worst, 2),
        "profit_streak": _streak(records, positive=True),
        "loss_streak": _streak(records, positive=False),
    }


def to_chart_frame(items: list[dict[str, Any]]):
    try:
        import pandas as pd
    except Exception:  # pragma: no cover
        return None
    records = sorted((_normalize_record(item) for item in items), key=lambda item: item["date"])
    if not records:
        return None
    return pd.DataFrame(
        {
            "date": [item["date"] for item in records],
            "daily_profit": [item["daily_profit"] for item in records],
            "daily_profit_rate": [item["daily_profit_rate"] for item in records],
        }
    )


def _normalize_record(item: dict[str, Any]) -> dict[str, Any]:
    date_value = str(item.get("date") or date.today().isoformat())
    return {
        "date": date_value,
        "total_amount": round(_to_float(item.get("total_amount")) or 0.0, 2),
        "daily_profit": round(_to_float(item.get("daily_profit")) or 0.0, 2),
        "daily_profit_rate": round(_to_float(item.get("daily_profit_rate")) or 0.0, 2),
        "notes": item.get("notes") or "",
        "snapshot_funds": [
            {
                "fund_code": str(fund.get("fund_code") or "").strip(),
                "fund_name": str(fund.get("fund_name") or "待确认").strip(),
                "amount": round(_to_float(fund.get("amount")) or 0.0, 2),
                "daily_change": round(_to_float(fund.get("daily_change")) or 0.0, 2),
                "profit": round(_to_float(fund.get("profit")) or 0.0, 2),
                "profit_rate": round(_to_float(fund.get("profit_rate")) or 0.0, 2),
            }
            for fund in item.get("snapshot_funds", [])
            if isinstance(fund, dict)
        ],
    }


def _to_float(value: Any) -> float | None:
    if value in {None, ""}:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _streak(records: list[dict[str, Any]], *, positive: bool) -> int:
    streak = 0
    for item in reversed(records):
        value = _to_float(item.get("daily_profit")) or 0.0
        if positive and value > 0:
            streak += 1
            continue
        if not positive and value < 0:
            streak += 1
            continue
        break
    return streak
