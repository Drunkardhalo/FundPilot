from __future__ import annotations

from typing import Any, MutableMapping


PRIVATE_FORM_FIELDS = {
    "holding_amount",
    "holding_profit",
    "holding_return",
    "holding_return_rate",
    "daily_return",
}
PUBLIC_MARKET_PREFILL_FIELDS = {
    "name",
    "code",
    "nav",
    "return_1m",
    "return_3m",
    "return_1y",
    "latest_nav",
    "estimated_nav",
    "estimated_change",
    "daily_change",
    "return_7d",
    "return_30d",
    "return_90d",
    "update_time",
    "data_source",
    "is_real_data",
}


def clear_private_form_fields_for_code_change(state: MutableMapping[str, Any], prefix: str, new_code: str) -> bool:
    previous_code = str(state.get("last_market_prefill_code") or "")
    current_code = str(new_code or "").strip()
    if not current_code or previous_code == current_code:
        state["last_market_prefill_code"] = current_code
        return False
    for field in PRIVATE_FORM_FIELDS:
        state.pop(f"{prefix}_{field}", None)
    state["last_market_prefill_code"] = current_code
    return True


def public_market_prefill(snapshot: dict[str, Any], prefill: dict[str, Any]) -> dict[str, Any]:
    merged = dict(prefill)
    merged.setdefault("name", snapshot.get("fund_name"))
    merged.setdefault("code", snapshot.get("fund_code"))
    return {
        key: value
        for key, value in merged.items()
        if key in PUBLIC_MARKET_PREFILL_FIELDS and value not in {None, ""}
    }


def apply_public_market_prefill_to_state(
    state: MutableMapping[str, Any],
    prefix: str,
    prefill: dict[str, Any],
    *,
    allow_overwrite: bool = False,
) -> None:
    code = str(prefill.get("code") or "").strip()
    clear_private_form_fields_for_code_change(state, prefix, code)
    field_map = {
        "name": "name",
        "code": "code",
        "nav": "nav",
        "daily_change": "daily_return",
        "return_30d": "return_1m",
        "return_90d": "return_3m",
        "return_1y": "return_1y",
        "latest_high": "latest_high",
        "previous_high": "previous_high",
        "latest_low": "latest_low",
        "previous_low": "previous_low",
        "ma_deviation": "ma_deviation",
        "acceleration": "acceleration",
    }
    for field, value in prefill.items():
        target = field_map.get(field)
        if not target:
            continue
        widget_key = f"{prefix}_{target}"
        if allow_overwrite or not state.get(widget_key):
            state[widget_key] = str(value)
