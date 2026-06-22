from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any

from fund_trend.json_store import DATA_DIR, load_json, save_json


USER_MEMORY_PATH = DATA_DIR / "user_memory.json"

METRIC_FIELDS = (
    "nav",
    "daily_return",
    "return_1m",
    "return_3m",
    "return_1y",
    "holding_profit",
    "holding_return",
    "latest_high",
    "previous_high",
    "latest_low",
    "previous_low",
    "ma_deviation",
    "acceleration",
    "theme_heat",
)

DEFAULT_USER_MEMORY: dict[str, Any] = {
    "last_selected_funds": [],
    "last_inputs": {
        "fund_name": "",
        "fund_code": "",
        "position": "",
        "metrics": {},
    },
}


def load_user_memory(path: str | Path = USER_MEMORY_PATH) -> dict[str, Any]:
    data = load_json(path, DEFAULT_USER_MEMORY)
    return normalize_user_memory(data)


def save_user_memory(memory: dict[str, Any], path: str | Path = USER_MEMORY_PATH) -> dict[str, Any]:
    normalized = normalize_user_memory(memory)
    save_json(path, normalized)
    return normalized


def clear_user_memory(path: str | Path = USER_MEMORY_PATH) -> dict[str, Any]:
    clean = deepcopy(DEFAULT_USER_MEMORY)
    save_json(path, clean)
    return clean


def normalize_user_memory(memory: Any) -> dict[str, Any]:
    if not isinstance(memory, dict):
        return deepcopy(DEFAULT_USER_MEMORY)

    normalized = deepcopy(DEFAULT_USER_MEMORY)

    funds = memory.get("last_selected_funds")
    if isinstance(funds, list):
        normalized["last_selected_funds"] = [_normalize_memory_fund(item) for item in funds if isinstance(item, dict)]

    last_inputs = memory.get("last_inputs")
    if isinstance(last_inputs, dict):
        metrics = last_inputs.get("metrics") if isinstance(last_inputs.get("metrics"), dict) else {}
        normalized["last_inputs"] = {
            "fund_name": str(last_inputs.get("fund_name") or ""),
            "fund_code": str(last_inputs.get("fund_code") or ""),
            "position": "" if last_inputs.get("position") is None else str(last_inputs.get("position") or ""),
            "metrics": {key: value for key, value in metrics.items() if key in METRIC_FIELDS and value not in {None, ""}},
        }

    return normalized


def remember_fund_input(memory: dict[str, Any], fund: dict[str, Any], *, limit: int = 8) -> dict[str, Any]:
    normalized = normalize_user_memory(memory)
    code = str(fund.get("code") or fund.get("fund_code") or "").strip()
    name = str(fund.get("name") or fund.get("fund_name") or "").strip()
    position = fund.get("holding_amount")
    metrics = {field: fund.get(field) for field in METRIC_FIELDS if fund.get(field) not in {None, ""}}

    normalized["last_inputs"] = {
        "fund_name": name,
        "fund_code": code,
        "position": "" if position is None else str(position),
        "metrics": metrics,
    }

    if code or name:
        item = _normalize_memory_fund(
            {
                "fund_name": name or "待确认",
                "fund_code": code,
                "theme": fund.get("theme") or "主题待确认",
                "updated_at": fund.get("updated_at") or datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
        )
        existing = [
            current
            for current in normalized["last_selected_funds"]
            if not _same_memory_fund(current, item)
        ]
        normalized["last_selected_funds"] = [item, *existing][:limit]

    return normalized


def memory_last_inputs_as_fund(memory: dict[str, Any]) -> dict[str, Any]:
    normalized = normalize_user_memory(memory)
    last_inputs = normalized["last_inputs"]
    metrics = last_inputs.get("metrics") or {}
    fund = {
        "name": last_inputs.get("fund_name") or "",
        "code": last_inputs.get("fund_code") or "",
        "theme": None,
        "theme_heat": metrics.get("theme_heat") or 50,
        "holding_amount": last_inputs.get("position") or None,
    }
    for field, value in metrics.items():
        fund[field] = value
    return fund


def memory_funds_for_pool(memory: dict[str, Any]) -> list[dict[str, Any]]:
    normalized = normalize_user_memory(memory)
    last_inputs = memory_last_inputs_as_fund(normalized)
    last_code = str(last_inputs.get("code") or "")
    last_name = str(last_inputs.get("name") or "")
    funds: list[dict[str, Any]] = []

    for item in normalized["last_selected_funds"]:
        code = item.get("fund_code") or ""
        name = item.get("fund_name") or ""
        if not code and not name:
            continue
        fund = {
            "name": name or "待确认",
            "code": code,
            "theme": item.get("theme") or "主题待确认",
            "updated_at": item.get("updated_at"),
            "is_memory": True,
            "data_label": "记忆数据",
        }
        if (code and code == last_code) or (not code and name == last_name):
            for key, value in last_inputs.items():
                if key in {"name", "code"}:
                    continue
                if value not in {None, ""}:
                    fund[key] = value
            for key, value in (last_inputs.get("metrics") or {}).items():
                if value not in {None, ""}:
                    fund[key] = value
        funds.append(fund)

    if not funds and (last_code or last_name):
        fund = {
            "name": last_name or "待确认",
            "code": last_code,
            "theme": "主题待确认",
            "is_memory": True,
            "data_label": "记忆数据",
        }
        for key, value in last_inputs.items():
            if key in {"name", "code"}:
                continue
            if value not in {None, ""}:
                fund[key] = value
        funds.append(fund)

    return funds


def has_user_memory(memory: dict[str, Any]) -> bool:
    normalized = normalize_user_memory(memory)
    last_inputs = normalized["last_inputs"]
    return bool(normalized["last_selected_funds"] or last_inputs.get("fund_name") or last_inputs.get("fund_code"))


def _normalize_memory_fund(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "fund_name": str(item.get("fund_name") or item.get("name") or "待确认").strip(),
        "fund_code": str(item.get("fund_code") or item.get("code") or "").strip(),
        "theme": item.get("theme") or item.get("category") or "主题待确认",
        "updated_at": item.get("updated_at") or item.get("added_at") or datetime.now().strftime("%Y-%m-%d %H:%M"),
    }


def _same_memory_fund(left: dict[str, Any], right: dict[str, Any]) -> bool:
    left_code = left.get("fund_code")
    right_code = right.get("fund_code")
    if left_code and right_code:
        return left_code == right_code
    return left.get("fund_name") == right.get("fund_name")
