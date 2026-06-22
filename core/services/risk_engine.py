from __future__ import annotations

from typing import Any


def risk_band(risk_score: int | float | None) -> dict[str, Any]:
    score = 0 if risk_score is None else float(risk_score)
    if score > 80:
        return {
            "level": "high",
            "color": "red",
            "class_name": "risk-high",
            "action": "风险偏高，建议减仓/清仓观察",
        }
    if score >= 50:
        return {
            "level": "medium",
            "color": "orange",
            "class_name": "risk-mid",
            "action": "风险中等，适合继续观察并等待更清晰信号",
        }
    return {
        "level": "low",
        "color": "green",
        "class_name": "risk-low",
        "action": "风险较低，可作为可关注方向继续跟踪",
    }
