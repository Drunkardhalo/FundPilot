from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from fund_trend.json_store import DATA_DIR, load_json, save_json


PROFILE_PATH = DATA_DIR / "user_profile.json"

DEFAULT_PROFILE: dict[str, Any] = {
    "amount_range": "",
    "horizon": "",
    "max_drawdown": "",
    "risk_preference": "",
    "preferred_tracks": [],
    "auto_invest": "",
    "profile_card": {},
}


def load_profile(path: str | Path = PROFILE_PATH) -> dict[str, Any]:
    data = load_json(path, DEFAULT_PROFILE)
    if not isinstance(data, dict):
        save_json(path, DEFAULT_PROFILE)
        return deepcopy(DEFAULT_PROFILE)
    merged = deepcopy(DEFAULT_PROFILE)
    merged.update(data)
    if not isinstance(merged.get("preferred_tracks"), list):
        merged["preferred_tracks"] = []
    return merged


def save_profile(profile: dict[str, Any], path: str | Path = PROFILE_PATH) -> dict[str, Any]:
    normalized = normalize_profile(profile)
    normalized["profile_card"] = build_profile_card(normalized)
    save_json(path, normalized)
    return normalized


def normalize_profile(profile: dict[str, Any]) -> dict[str, Any]:
    normalized = deepcopy(DEFAULT_PROFILE)
    normalized.update(profile)
    tracks = normalized.get("preferred_tracks") or []
    normalized["preferred_tracks"] = list(dict.fromkeys(str(item) for item in tracks if item))
    return normalized


def is_profile_complete(profile: dict[str, Any] | None) -> bool:
    if not profile:
        return False
    required = ("amount_range", "horizon", "max_drawdown", "risk_preference", "auto_invest")
    return all(bool(profile.get(key)) for key in required)


def build_profile_card(profile: dict[str, Any]) -> dict[str, Any]:
    normalized = normalize_profile(profile)
    risk_preference = normalized.get("risk_preference")
    max_drawdown = normalized.get("max_drawdown")
    horizon = normalized.get("horizon")
    tracks = normalized.get("preferred_tracks", [])

    risk_level = _risk_level(risk_preference, max_drawdown)
    investment_type = _investment_type(risk_preference, horizon)
    direction = _portfolio_direction(risk_preference, tracks)

    notes: list[str] = []
    if max_drawdown == "5%":
        notes.append("回撤容忍度较低，需优先控制高波动主题占比。")
    if horizon == "短线：1个月内":
        notes.append("短线周期更容易受情绪影响，适合先设观察线。")
    if risk_preference == "激进":
        notes.append("激进画像也需要分散主题，避免单一赛道过度集中。")
    if not notes:
        notes.append("继续用手动记录和截图校正更新组合状态。")

    return {
        "risk_level": risk_level,
        "investment_type": investment_type,
        "portfolio_direction": direction,
        "notes": notes,
    }


def _risk_level(risk_preference: str, max_drawdown: str) -> str:
    if risk_preference == "稳健" or max_drawdown == "5%":
        return "低-中"
    if risk_preference == "激进" and max_drawdown == "30%":
        return "中-高"
    return "中"


def _investment_type(risk_preference: str, horizon: str) -> str:
    if risk_preference == "稳健":
        return "稳健型"
    if horizon == "短线：1个月内":
        return "短线波动型"
    if risk_preference == "激进":
        return "成长型"
    return "平衡型"


def _portfolio_direction(risk_preference: str, tracks: list[str]) -> str:
    growth_tracks = [track for track in tracks if track in {"AI", "半导体", "算力", "港股科技", "美股科技"}]
    if risk_preference == "稳健":
        return "宽基 + 债券 + 红利"
    if {"AI", "半导体", "算力"} & set(tracks):
        return "AI成长 + 宽基 + 红利"
    if growth_tracks:
        return "半导体 + 算力 + 纳指"
    return "宽基 + 红利 + 主题观察"
