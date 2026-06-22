from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fund_trend.analyzer import TrendAnalysis


PREDICTION_MODES = ("保守", "平衡", "激进")
FORBIDDEN_RECOMMENDATION_WORDS = ("保证上涨", "稳赚", "重仓买入", "必须买")

MODE_EXPLANATIONS = {
    "保守": "更看重风险评分、均线偏离和短线高度，适合低回撤用户。",
    "平衡": "综合趋势评分和风险评分，适合大多数用户作为辅助观察。",
    "激进": "更看重趋势强度、创新高、主题热度和加速度，适合能接受高波动和短线回撤的用户。",
}


@dataclass(frozen=True)
class PredictionView:
    mode: str
    explanation: str
    up_probability: int
    sideways_probability: int
    down_probability: int
    action_bias: str
    reason_summary: str
    risk_reminder: str
    suitable_for: str
    mode_cards: list[dict[str, Any]]
    consensus_note: str
    conservative_view: str
    balanced_view: str
    aggressive_view: str


def normalize_prediction_mode(mode: str | None) -> str:
    return mode if mode in PREDICTION_MODES else "平衡"


def build_prediction_view(
    analysis: TrendAnalysis,
    fund: dict[str, Any] | None = None,
    *,
    mode: str = "平衡",
) -> PredictionView:
    selected_mode = normalize_prediction_mode(mode)
    theme_heat = _to_int((fund or {}).get("theme_heat"), 50)
    created_new_high = bool((fund or {}).get("created_new_high"))
    pullback_to_support = bool((fund or {}).get("pullback_to_support"))
    ma_deviation = _to_float((fund or {}).get("ma_deviation"), 0.0)
    acceleration = _to_float((fund or {}).get("acceleration"), 0.0)
    short_height = _short_term_height(fund or {})

    mode_cards = [
        _mode_card("保守", analysis, theme_heat, created_new_high, pullback_to_support, ma_deviation, acceleration, short_height),
        _mode_card("平衡", analysis, theme_heat, created_new_high, pullback_to_support, ma_deviation, acceleration, short_height),
        _mode_card("激进", analysis, theme_heat, created_new_high, pullback_to_support, ma_deviation, acceleration, short_height),
    ]
    selected = next(card for card in mode_cards if card["mode"] == selected_mode)
    conservative_view = next(card["operation_tendency"] for card in mode_cards if card["mode"] == "保守")
    balanced_view = next(card["operation_tendency"] for card in mode_cards if card["mode"] == "平衡")
    aggressive_view = next(card["operation_tendency"] for card in mode_cards if card["mode"] == "激进")
    consensus_note = _consensus_note(mode_cards)

    _assert_safe(selected["operation_tendency"])
    for card in mode_cards:
        _assert_safe(card["operation_tendency"])
        _assert_safe(card["reason_summary"])
    return PredictionView(
        mode=selected_mode,
        explanation=MODE_EXPLANATIONS[selected_mode],
        up_probability=selected["up_probability"],
        sideways_probability=selected["sideways_probability"],
        down_probability=selected["down_probability"],
        action_bias=selected["operation_tendency"],
        reason_summary=selected["reason_summary"],
        risk_reminder=selected["risk_reminder"],
        suitable_for=selected["suitable_for"],
        mode_cards=mode_cards,
        consensus_note=consensus_note,
        conservative_view=conservative_view,
        balanced_view=balanced_view,
        aggressive_view=aggressive_view,
    )


def _mode_card(
    mode: str,
    analysis: TrendAnalysis,
    theme_heat: int,
    created_new_high: bool,
    pullback_to_support: bool,
    ma_deviation: float,
    acceleration: float,
    short_height: float,
) -> dict[str, Any]:
    up = float(analysis.up_probability)
    sideways = float(analysis.sideways_probability)
    down = float(analysis.down_probability)
    high_position = short_height >= 78 or ma_deviation >= 8
    high_risk = analysis.risk_score >= 72
    strong_trend = analysis.trend_score >= 66

    if mode == "保守":
        penalty = max(0, analysis.risk_score - 48) * 0.34 + max(0, short_height - 62) * 0.18 + max(0, ma_deviation - 5) * 0.45
        up -= penalty
        down += penalty * 0.75
        sideways += max(0, analysis.risk_score - 55) * 0.15
        if high_risk and high_position:
            tendency = "风险偏高，建议不追高，等待回撤确认"
        elif strong_trend and analysis.risk_score < 55:
            tendency = "趋势较强，可继续观察并控制仓位"
        elif pullback_to_support and analysis.risk_score < 65:
            tendency = "接近支撑，可观察确认后再分批"
        else:
            tendency = "先控制仓位，等待更清晰的支撑信号"
        reason = f"保守模式优先看风险评分 {analysis.risk_score}、短线高度 {short_height:.0f}% 和均线偏移 {ma_deviation:.1f}%"
        reminder = "高位或高波动时优先保护本金，避免追高。"
        suitable_for = "低回撤、稳健型、短线承压能力较弱的用户"
    elif mode == "激进":
        bonus = max(0, analysis.trend_score - 55) * 0.26 + max(0, theme_heat - 65) * 0.12 + max(0, acceleration) * 0.35
        if created_new_high:
            bonus += 4
        if pullback_to_support:
            bonus += 2
        up += bonus
        sideways -= bonus * 0.18
        down += max(0, analysis.risk_score - 84) * 0.12
        if strong_trend and (theme_heat >= 75 or created_new_high):
            tendency = "高波动博弈方向，等待回踩后小仓位观察"
        elif analysis.trend_score >= 60 and acceleration >= 2:
            tendency = "动量仍在，可小仓位试探并设置止损"
        elif high_risk:
            tendency = "波动偏大，只适合等待回踩后轻仓试探"
        else:
            tendency = "弹性有限，先观察是否放量"
        reason = f"激进模式更看重趋势评分 {analysis.trend_score}、主题热度 {theme_heat}、创新高和加速度 {acceleration:.1f}"
        reminder = "该模式适合能接受高波动和短线回撤的用户。"
        suitable_for = "激进型、能接受短线波动、愿意用小仓位观察的用户"
    else:
        trend_bonus = (analysis.trend_score - 50) * 0.14
        risk_penalty = max(0, analysis.risk_score - 60) * 0.16
        up += trend_bonus - risk_penalty
        downside_add = max(0, analysis.risk_score - analysis.trend_score) * 0.12
        down += downside_add
        if strong_trend and high_risk:
            tendency = "趋势较强但风险偏高，继续观察并避免盲目追高"
        elif strong_trend and pullback_to_support:
            tendency = "趋势较强，等待回踩确认更稳"
        elif analysis.trend_score >= 58:
            tendency = "可继续观察持有，控制加仓节奏"
        else:
            tendency = "趋势分歧，继续观察"
        reason = f"平衡模式同时参考趋势评分 {analysis.trend_score} 与风险评分 {analysis.risk_score}"
        reminder = "趋势与风险冲突时，以等待回踩和控制加仓为主。"
        suitable_for = "多数用户、平衡型或中线观察用户"

    up, sideways, down = _normalize_probabilities(up, sideways, down)
    return {
        "mode": mode,
        "core_judgement": _core_judgement(analysis, mode, high_position, pullback_to_support, created_new_high),
        "operation_tendency": tendency,
        "risk_reminder": reminder,
        "suitable_for": suitable_for,
        "reason_summary": reason,
        "up_probability": up,
        "sideways_probability": sideways,
        "down_probability": down,
        "highlight_text": MODE_EXPLANATIONS[mode],
    }


def _core_judgement(
    analysis: TrendAnalysis,
    mode: str,
    high_position: bool,
    pullback_to_support: bool,
    created_new_high: bool,
) -> str:
    if mode == "保守" and (analysis.risk_score >= 70 or high_position):
        return "风险权重较高，优先等待回撤和支撑确认"
    if mode == "激进" and analysis.trend_score >= 65 and created_new_high:
        return "趋势弹性较强，但波动容忍要求高"
    if pullback_to_support and analysis.risk_score < 70:
        return "价格接近支撑，适合进一步观察确认"
    if analysis.trend_score >= 65:
        return "趋势结构偏强，仍需留意风险评分"
    if analysis.risk_score >= 70:
        return "风险信号偏强，先观察风险来源"
    return "信号分歧，等待更多净值与涨跌幅数据"


def _consensus_note(cards: list[dict[str, Any]]) -> str:
    tendencies = {card["operation_tendency"] for card in cards}
    probabilities = {(card["up_probability"], card["sideways_probability"], card["down_probability"]) for card in cards}
    if len(tendencies) == 1 and len(probabilities) == 1:
        return "三种模式均指向相同结论，说明当前信号较一致。"
    return ""


def _normalize_probabilities(up: int | float, sideways: int | float, down: int | float) -> tuple[int, int, int]:
    up = max(5, float(up))
    sideways = max(10, float(sideways))
    down = max(5, float(down))
    total = up + sideways + down
    up_int = int(round(up / total * 100))
    sideways_int = int(round(sideways / total * 100))
    down_int = 100 - up_int - sideways_int
    return up_int, sideways_int, down_int


def _to_float(value: Any, default: float) -> float:
    try:
        if value in {None, ""}:
            return default
        return float(str(value).replace("%", "").replace(",", ""))
    except (TypeError, ValueError):
        return default


def _to_int(value: Any, default: int) -> int:
    return int(round(_to_float(value, float(default))))


def _short_term_height(fund: dict[str, Any]) -> float:
    nav = _to_float(fund.get("latest_nav") or fund.get("estimated_nav") or fund.get("nav"), 0.0)
    low = _to_float(fund.get("latest_low"), 0.0)
    high = _to_float(fund.get("latest_high"), 0.0)
    if nav and low and high and high > low:
        return max(0.0, min(100.0, (nav - low) / (high - low) * 100))
    return _to_float(fund.get("short_term_height"), 50.0)


def _assert_safe(text: str) -> None:
    if any(word in text for word in FORBIDDEN_RECOMMENDATION_WORDS):
        raise ValueError("prediction wording contains forbidden investment promise")
