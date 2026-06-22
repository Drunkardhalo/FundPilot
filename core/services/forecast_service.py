from __future__ import annotations

from typing import Any

from core.services.analytics_service import AnalyticsService
from core.services.mode_engine import normalize_mode
from fund_trend.fund_store import parse_optional_float


DISCLAIMER = "仅供辅助参考，不构成投资建议"


class ForecastService:
    def __init__(self, analytics: AnalyticsService | None = None):
        self.analytics = analytics or AnalyticsService()

    def forecast_tplus(self, fund: dict[str, Any], mode: str | None = "balanced") -> dict[str, Any]:
        analysis = self.analytics.analyze(fund)
        normalized_mode = normalize_mode(mode)
        if analysis is None:
            normalized_mode = normalize_mode(mode)
            return {
                "next_1d_up_probability": 30,
                "next_2d_up_probability": 30,
                "sideways_probability": 45,
                "downside_probability": 25,
                "confidence": "low",
                "operation_tendency": "数据不足，先补充净值和涨跌幅后再判断",
                "reason_summary": f"{normalized_mode}模式：数据不足，短期倾向只能作为低置信度观察。请补充净值、涨跌幅或真实行情字段。",
                "disclaimer": DISCLAIMER,
            }

        daily_change = parse_optional_float(fund.get("daily_change") or fund.get("daily_return")) or 0.0
        tracking_change = parse_optional_float(fund.get("tracking_index_change_pct") or fund.get("tracking_change_pct"))
        return_7d = parse_optional_float(fund.get("return_7d")) or 0.0
        return_30d = parse_optional_float(fund.get("return_30d") or fund.get("return_1m")) or 0.0
        return_90d = parse_optional_float(fund.get("return_90d") or fund.get("return_3m")) or 0.0
        momentum = _clamp((return_7d * 1.5 + return_30d * 0.45 + return_90d * 0.18 + daily_change * 1.2), -30, 35)
        short_term_height = _short_term_height(fund, analysis.risk_score)

        up_1d = 34 + (analysis.trend_score - 50) * 0.32 - (analysis.risk_score - 50) * 0.12
        up_1d += momentum * 0.28
        up_2d = up_1d + (return_30d * 0.12) - max(0, analysis.risk_score - 70) * 0.08
        downside = 28 + (50 - analysis.trend_score) * 0.22 + max(0, analysis.risk_score - 55) * 0.22
        downside -= min(10, momentum * 0.12) if momentum > 0 else 0

        reason_bits = [
            f"趋势评分 {analysis.trend_score}",
            f"风险评分 {analysis.risk_score}",
            f"短期动量 {momentum:.1f}",
            f"短线高度 {short_term_height:.0f}%",
        ]

        if tracking_change is not None:
            if tracking_change > 1.5:
                up_1d += min(7, tracking_change * 1.6)
                up_2d += min(6, tracking_change * 1.3)
                downside -= min(5, tracking_change * 1.1)
                reason_bits.append(f"跟踪指数盘中上涨 {tracking_change:.2f}%，作为短期情绪加分")
            elif tracking_change < -1.5:
                risk_add = min(8, abs(tracking_change) * 1.7)
                up_1d -= risk_add * 0.7
                up_2d -= risk_add * 0.6
                downside += risk_add
                reason_bits.append(f"跟踪指数盘中下跌 {tracking_change:.2f}%，作为短期风险提醒")
            else:
                reason_bits.append(f"跟踪指数盘中波动 {tracking_change:.2f}%")
            reason_bits.append("盘中指数波动仅作参考，不代表基金最终净值")

        if normalized_mode == "保守":
            penalty = max(0, analysis.risk_score - 52) * 0.34 + max(0, short_term_height - 68) * 0.18
            penalty += max(0, (parse_optional_float(fund.get("ma_deviation")) or 0.0) - 6) * 0.38
            up_1d -= penalty
            up_2d -= penalty * 0.9
            downside += penalty * 0.7
            operation = "风险偏高，建议不追高，等待回撤确认" if analysis.risk_score >= 70 else "控制仓位，观察支撑是否有效"
            reason_bits.append("保守模式下高风险、高位和均线偏离会明显压低上行概率")
        elif normalized_mode == "激进":
            theme_heat = parse_optional_float(fund.get("theme_heat")) or 50.0
            new_high_bonus = 4 if fund.get("created_new_high") else 0
            bonus = max(0, analysis.trend_score - 55) * 0.3 + max(0, momentum) * 0.22 + max(0, theme_heat - 70) * 0.08 + new_high_bonus
            up_1d += bonus
            up_2d += bonus * 1.05
            downside += max(0, analysis.risk_score - 82) * 0.08
            operation = "高波动博弈，等待回踩后小仓位观察" if analysis.trend_score >= 62 else "弹性有限，先观察是否放量"
            reason_bits.append("激进模式更看重趋势、动量、主题热度和创新高，但需接受高波动")
        else:
            operation = "趋势较强但风险偏高，继续观察并避免盲目追高" if analysis.trend_score >= 62 and analysis.risk_score >= 65 else "综合趋势与风险，持有但控制加仓节奏"
            reason_bits.append("平衡模式综合趋势与风险")

        up_1d = _clamp(up_1d, 8, 72)
        up_2d = _clamp(up_2d, 8, 74)
        downside = _clamp(downside, 8, 70)
        sideways = _clamp(100 - ((up_1d + up_2d) / 2) - downside, 12, 68)

        confidence = "medium"
        if not fund.get("is_real_data") and not any(fund.get(key) is not None for key in ("return_7d", "return_30d", "return_90d")):
            confidence = "low"
            reason_bits.append("部分数据来自用户录入")
        elif analysis.risk_score >= 80:
            confidence = "medium"
            reason_bits.append("高风险会降低结论稳定性")

        return {
            "next_1d_up_probability": int(round(up_1d)),
            "next_2d_up_probability": int(round(up_2d)),
            "sideways_probability": int(round(sideways)),
            "downside_probability": int(round(downside)),
            "confidence": confidence,
            "operation_tendency": operation,
            "reason_summary": "；".join(reason_bits),
            "disclaimer": DISCLAIMER,
        }


def _short_term_height(fund: dict[str, Any], fallback_risk: int) -> float:
    nav = parse_optional_float(fund.get("latest_nav") or fund.get("estimated_nav") or fund.get("nav"))
    low = parse_optional_float(fund.get("latest_low"))
    high = parse_optional_float(fund.get("latest_high"))
    if nav is None or low is None or high is None or high <= low:
        return _clamp(float(fallback_risk), 0, 100)
    return _clamp((nav - low) / (high - low) * 100, 0, 100)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))
