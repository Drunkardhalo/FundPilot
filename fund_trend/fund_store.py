from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from typing import Any, MutableMapping

from fund_trend.defaults import DEFAULT_FUNDS


ANALYSIS_FIELDS = {
    "trend_score",
    "risk_score",
    "risk_level",
    "up_probability",
    "sideways_probability",
    "down_probability",
    "action",
    "updated_at",
}

DATA_FIELDS = {
    "nav",
    "daily_return",
    "return_1m",
    "return_3m",
    "return_1y",
    "holding_amount",
    "holding_profit",
    "holding_return",
    "latest_high",
    "previous_high",
    "latest_low",
    "previous_low",
    "ma_deviation",
    "acceleration",
    "pullback_to_support",
    "created_new_high",
    "high_pullback",
}

RESET_FIELDS = DATA_FIELDS | ANALYSIS_FIELDS | {"confirmed"}

REQUIRED_ANALYSIS_FIELDS = ("nav", "daily_return", "return_1m", "return_3m", "return_1y")
DATA_INSUFFICIENT_MESSAGE = "数据不足，需补充净值或涨跌幅后再分析。"
STALE_SESSION_KEYS = {
    "analysis_result",
    "ocr_result",
    "ai_confirm_result",
    "selected_fund",
    "current_fund",
    "screenshot_analysis",
}

CONFIRM_FORM_PREFIX = "confirm_"


def make_default_pool() -> list[dict[str, Any]]:
    return [deepcopy(item) for item in DEFAULT_FUNDS]


def make_empty_pool() -> list[dict[str, Any]]:
    return []


def normalize_blank(value: Any) -> Any:
    if value == "":
        return None
    return value


def parse_optional_float(value: Any) -> float | None:
    value = normalize_blank(value)
    if value is None:
        return None
    if isinstance(value, str):
        cleaned = value.replace("%", "").replace("+", "").replace(",", "").strip()
        if cleaned in {"", "待确认"}:
            return None
        value = cleaned
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_optional_int(value: Any) -> int | None:
    parsed = parse_optional_float(value)
    if parsed is None:
        return None
    return int(round(parsed))


def display_value(value: Any, *, suffix: str = "", decimals: int = 2, thousands: bool = False) -> str:
    value = normalize_blank(value)
    if value is None:
        return "待确认"
    if isinstance(value, str):
        return value if value else "待确认"
    if isinstance(value, (int, float)):
        if thousands:
            rendered = f"{value:,.{decimals}f}"
        else:
            rendered = f"{value:.{decimals}f}"
        return f"{rendered}{suffix}"
    return str(value)


def form_seed_value(fund: dict[str, Any], extracted: dict[str, str], label: str, field: str) -> str:
    if extracted.get(label):
        return extracted[label].replace("%", "")
    value = fund.get(field)
    if value is None:
        return ""
    return str(value)


def has_analysis_data(fund: dict[str, Any]) -> bool:
    return all(parse_optional_float(fund.get(field)) is not None for field in REQUIRED_ANALYSIS_FIELDS)


def merge_fund(pool: list[dict[str, Any]], incoming: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
    code = str(incoming.get("code", "")).strip()
    if not code:
        raise ValueError("基金代码不能为空")

    clean = {key: normalize_blank(value) for key, value in incoming.items()}
    clean["code"] = code
    clean["name"] = str(clean.get("name") or "待确认").strip()
    clean["confirmed"] = bool(clean.get("confirmed", True))
    clean["updated_at"] = clean.get("updated_at") or datetime.now().strftime("%Y-%m-%d %H:%M")

    next_pool = [deepcopy(item) for item in pool]
    for fund in next_pool:
        if fund.get("code") == code:
            fund.update(clean)
            return next_pool, code

    next_pool.append(clean)
    return next_pool, code


def apply_analysis(pool: list[dict[str, Any]], code: str, analysis_fields: dict[str, Any]) -> list[dict[str, Any]]:
    next_pool = [deepcopy(item) for item in pool]
    for fund in next_pool:
        if fund.get("code") == code:
            fund.update(analysis_fields)
            return next_pool
    return next_pool


def clear_analysis(pool: list[dict[str, Any]], code: str) -> list[dict[str, Any]]:
    next_pool = [deepcopy(item) for item in pool]
    for fund in next_pool:
        if fund.get("code") == code:
            for field in ANALYSIS_FIELDS:
                fund.pop(field, None)
            return next_pool
    return next_pool


def reset_current_fund(pool: list[dict[str, Any]], code: str) -> list[dict[str, Any]]:
    next_pool = [deepcopy(item) for item in pool]
    for fund in next_pool:
        if fund.get("code") == code:
            for field in RESET_FIELDS:
                fund.pop(field, None)
            return next_pool
    return next_pool


def reset_default_pool() -> list[dict[str, Any]]:
    return make_default_pool()


def selected_code_after_delete(pool: list[dict[str, Any]], deleted_code: str, fallback_code: str | None = None) -> str | None:
    if fallback_code and any(fund.get("code") == fallback_code for fund in pool):
        return fallback_code
    if pool:
        return str(pool[0]["code"])
    return None


def apply_pending_selected_code(state: MutableMapping[str, Any]) -> None:
    if "pending_selected_code" not in state:
        pool = state.get("fund_pool", [])
        codes = {fund.get("code") for fund in pool}
        if state.get("selected_code") not in codes:
            state["selected_code"] = str(pool[0]["code"]) if pool else None
        return

    pending = state.pop("pending_selected_code", None)
    pool = state.get("fund_pool", [])
    codes = {fund.get("code") for fund in pool}
    if pending in codes or pending is None:
        state["selected_code"] = pending
        return
    if state.get("selected_code") not in codes:
        state["selected_code"] = str(pool[0]["code"]) if pool else None


def schedule_confirm_form_reset(
    state: MutableMapping[str, Any],
    *,
    fields: set[str] | None = None,
    clear_ocr: bool = True,
    focus: bool = True,
) -> None:
    state["pending_confirm_form_reset"] = True
    state["confirm_blank_fields"] = {"*"} if fields is None else set(fields)
    state["pending_clear_ocr"] = clear_ocr
    state["focus_confirm_form"] = focus
    state["form_version"] = int(state.get("form_version", 0)) + 1


def reset_form_state(
    state: MutableMapping[str, Any],
    *,
    clear_ocr: bool = True,
    clear_analysis_state: bool = True,
    increment_version: bool = True,
) -> None:
    for key in list(state.keys()):
        if str(key).startswith(CONFIRM_FORM_PREFIX):
            state.pop(key, None)
    for key in {"ocr_result", "ai_confirm_result", "ocr_temp_fields"}:
        state.pop(key, None)
    if clear_ocr:
        state["screenshot_analysis"] = None
    if clear_analysis_state:
        state["analysis_state"] = {"ready": False, "visible": False}
    if increment_version:
        state["form_version"] = int(state.get("form_version", 0)) + 1


def apply_pending_confirm_form_reset(state: MutableMapping[str, Any]) -> None:
    if not state.pop("pending_confirm_form_reset", False):
        return
    reset_form_state(
        state,
        clear_ocr=state.pop("pending_clear_ocr", False),
        clear_analysis_state=False,
        increment_version=False,
    )


def delete_fund(pool: list[dict[str, Any]], code: str) -> list[dict[str, Any]]:
    return [deepcopy(fund) for fund in pool if fund.get("code") != code]


def clear_stale_runtime_state(state: MutableMapping[str, Any]) -> None:
    for key in STALE_SESSION_KEYS:
        state.pop(key, None)


def reset_current_runtime_state(state: MutableMapping[str, Any], code: str) -> None:
    state["fund_pool"] = reset_current_fund(state.get("fund_pool", []), code)
    clear_stale_runtime_state(state)
    state["screenshot_analysis"] = None
    state["form_version"] = int(state.get("form_version", 0)) + 1
    state["notice"] = "已重置当前基金"


def reset_default_runtime_state(state: MutableMapping[str, Any]) -> None:
    state["fund_pool"] = reset_default_pool()
    state["pending_selected_code"] = state["fund_pool"][0]["code"] if state["fund_pool"] else None
    clear_stale_runtime_state(state)
    state["screenshot_analysis"] = None
    state["form_version"] = int(state.get("form_version", 0)) + 1
    state["notice"] = "已载入示例基金池"


def delete_current_runtime_state(state: MutableMapping[str, Any], code: str) -> None:
    next_pool = delete_fund(state.get("fund_pool", []), code)
    state["fund_pool"] = next_pool
    state["pending_selected_code"] = selected_code_after_delete(next_pool, code)
    clear_stale_runtime_state(state)
    state["screenshot_analysis"] = None
    state["form_version"] = int(state.get("form_version", 0)) + 1
    state["notice"] = "已删除当前基金"
