from __future__ import annotations

from dataclasses import replace
from typing import Any

from core.services.mode_engine import build_mode_view
from core.services.risk_engine import risk_band
from fund_trend.analyzer import FundInput, TrendAnalysis, analyze_fund
from fund_trend.fund_store import has_analysis_data, parse_optional_float, parse_optional_int


class AnalyticsService:
    def has_required_data(self, fund: dict[str, Any] | None) -> bool:
        if not fund:
            return False
        if has_analysis_data(fund):
            return True
        return parse_optional_float(fund.get("latest_nav") or fund.get("estimated_nav") or fund.get("nav")) is not None

    def build_input(self, fund: dict[str, Any]) -> FundInput:
        nav = parse_optional_float(fund.get("latest_nav") or fund.get("estimated_nav") or fund.get("nav")) or 1.0
        daily_return = parse_optional_float(fund.get("daily_change") or fund.get("daily_return")) or 0.0
        return_1m = parse_optional_float(fund.get("return_30d") or fund.get("return_1m")) or 0.0
        return_3m = parse_optional_float(fund.get("return_90d") or fund.get("return_3m")) or 0.0
        return_1y = parse_optional_float(fund.get("return_1y")) or 0.0
        momentum = parse_optional_float(fund.get("momentum"))
        if momentum is None:
            momentum = (parse_optional_float(fund.get("return_7d")) or 0.0) - daily_return
        latest_high = parse_optional_float(fund.get("latest_high")) or nav * 1.08
        previous_high = parse_optional_float(fund.get("previous_high")) or nav * 1.03
        latest_low = parse_optional_float(fund.get("latest_low")) or nav * 0.98
        previous_low = parse_optional_float(fund.get("previous_low")) or nav * 0.95
        return FundInput(
            name=str(fund.get("name") or "待确认"),
            code=str(fund.get("code") or ""),
            nav=nav,
            daily_return=daily_return,
            return_1m=return_1m,
            return_3m=return_3m,
            return_1y=return_1y,
            holding_amount=parse_optional_float(fund.get("holding_amount")) or 0.0,
            holding_profit=parse_optional_float(fund.get("holding_profit")) or 0.0,
            holding_return=parse_optional_float(fund.get("holding_return")) or 0.0,
            latest_high=latest_high,
            previous_high=previous_high,
            latest_low=latest_low,
            previous_low=previous_low,
            ma_deviation=parse_optional_float(fund.get("ma_deviation")) or 0.0,
            acceleration=parse_optional_float(fund.get("acceleration")) or momentum or 0.0,
            pullback_to_support=bool(fund.get("pullback_to_support", False)),
            theme_heat=parse_optional_int(fund.get("theme_heat")) or 50,
            created_new_high=bool(fund.get("created_new_high", False)),
            high_pullback=bool(fund.get("high_pullback", False)),
            updated_at=str(fund.get("updated_at") or ""),
        )

    def analyze(self, fund: dict[str, Any] | None) -> TrendAnalysis | None:
        if not self.has_required_data(fund):
            return None
        analysis = analyze_fund(self.build_input(fund))
        return self._apply_tracking_sentiment(analysis, fund or {})

    def risk_view(self, analysis: TrendAnalysis | None) -> dict[str, Any]:
        return risk_band(analysis.risk_score if analysis else None)

    def prediction_view(self, analysis: TrendAnalysis, fund: dict[str, Any], mode: str | None = None):
        return build_mode_view(analysis, fund, mode)

    def derive_trend_structure(self, history: list[dict[str, Any]], *, window: int = 20) -> dict[str, Any]:
        rows = [
            {"date": row.get("date"), "nav": parse_optional_float(row.get("nav")), "change_pct": parse_optional_float(row.get("change_pct"))}
            for row in history
        ]
        rows = [row for row in rows if row["nav"] is not None]
        if len(rows) < max(8, min(window, 20)):
            return {
                "ok": False,
                "message": "历史数据不足，需手动补充",
                "derived_fields": {},
                "missing_fields": [
                    "最近高点净值",
                    "最近低点净值",
                    "前一高点净值",
                    "前一低点净值",
                    "均线偏移",
                    "短线高度 / 加速度",
                ],
            }

        recent = rows[-window:] if len(rows) >= window else rows
        previous = rows[-window * 2 : -window] if len(rows) >= window * 2 else rows[: max(1, len(rows) - len(recent))]
        navs = [float(row["nav"]) for row in recent]
        previous_navs = [float(row["nav"]) for row in previous] or navs
        current_nav = navs[-1]
        latest_high = max(navs)
        latest_low = min(navs)
        previous_high = max(previous_navs)
        previous_low = min(previous_navs)
        ma_window = [float(row["nav"]) for row in rows[-20:]]
        ma20 = sum(ma_window) / len(ma_window)
        ma_deviation = (current_nav - ma20) / ma20 * 100 if ma20 else 0.0
        short_height = (current_nav - latest_low) / (latest_high - latest_low) * 100 if latest_high > latest_low else 50.0
        five_days_ago = float(rows[-6]["nav"]) if len(rows) >= 6 else float(rows[0]["nav"])
        acceleration = (current_nav - five_days_ago) / five_days_ago * 100 if five_days_ago else 0.0
        support_gap = abs(current_nav - latest_low) / latest_low * 100 if latest_low else 999.0
        high_gap = (latest_high - current_nav) / latest_high * 100 if latest_high else 0.0

        return {
            "ok": True,
            "message": "",
            "derived_fields": {
                "latest_high": round(latest_high, 4),
                "latest_low": round(latest_low, 4),
                "previous_high": round(previous_high, 4),
                "previous_low": round(previous_low, 4),
                "ma_deviation": round(ma_deviation, 2),
                "acceleration": round(acceleration, 2),
                "short_term_height": round(short_height, 2),
                "created_new_high": current_nav >= latest_high,
                "high_pullback": high_gap >= 3 and short_height >= 60,
                "pullback_to_support": support_gap <= 2.5,
            },
            "missing_fields": [],
            "history_points": len(rows),
        }

    def _apply_tracking_sentiment(self, analysis: TrendAnalysis, fund: dict[str, Any]) -> TrendAnalysis:
        tracking_change = parse_optional_float(fund.get("tracking_index_change_pct") or fund.get("tracking_change_pct"))
        if tracking_change is None or abs(tracking_change) <= 1.5:
            return analysis

        note = "盘中指数波动仅作参考，不代表基金最终净值。"
        factor_scores = dict(analysis.factor_scores)
        risk_notes = list(analysis.risk_notes)
        if note not in risk_notes:
            risk_notes.append(note)

        if tracking_change > 1.5:
            factor_scores["跟踪指数盘中情绪"] = min(100, 62 + int(round(tracking_change * 6)))
            trend_score = min(100, analysis.trend_score + min(8, int(round(tracking_change * 2))))
            risk_score = analysis.risk_score
            up_probability = min(85, analysis.up_probability + min(5, int(round(tracking_change))))
            down_probability = max(5, analysis.down_probability - min(4, int(round(tracking_change))))
        else:
            factor_scores["跟踪指数盘中情绪"] = max(0, 38 + int(round(tracking_change * 6)))
            trend_score = max(0, analysis.trend_score - min(5, int(round(abs(tracking_change)))))
            risk_score = min(100, analysis.risk_score + min(8, int(round(abs(tracking_change) * 2))))
            up_probability = max(5, analysis.up_probability - min(4, int(round(abs(tracking_change)))))
            down_probability = min(85, analysis.down_probability + min(5, int(round(abs(tracking_change)))))

        sideways_probability = max(5, 100 - up_probability - down_probability)
        if up_probability + sideways_probability + down_probability != 100:
            down_probability = 100 - up_probability - sideways_probability

        return replace(
            analysis,
            trend_score=trend_score,
            risk_score=risk_score,
            up_probability=up_probability,
            sideways_probability=sideways_probability,
            down_probability=down_probability,
            factor_scores=factor_scores,
            risk_notes=risk_notes,
            short_term_view=f"{analysis.short_term_view} {note}",
        )
