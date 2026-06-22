from __future__ import annotations

from fund_trend.prediction_modes import build_prediction_view, normalize_prediction_mode


MODE_MAP = {
    "conservative": "保守",
    "balanced": "平衡",
    "aggressive": "激进",
    "保守": "保守",
    "平衡": "平衡",
    "激进": "激进",
}


def normalize_mode(mode: str | None) -> str:
    return MODE_MAP.get(str(mode or "").strip(), normalize_prediction_mode(mode))


def build_mode_view(analysis, fund: dict, mode: str | None = None):
    return build_prediction_view(analysis, fund, mode=normalize_mode(mode))
