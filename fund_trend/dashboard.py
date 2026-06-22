from __future__ import annotations

from datetime import date
from typing import Any

from fund_trend.daily_return_store import summarize_daily_returns


EMPTY_DASHBOARD_MESSAGE = "还没有收益记录。你可以先添加基金，或记录今天的收益。"


def build_dashboard_summary(
    fund_pool: list[dict[str, Any]],
    watchlist: list[dict[str, Any]],
    daily_returns: list[dict[str, Any]],
    portfolio_diagnosis: dict[str, Any] | None,
    *,
    today: str | None = None,
) -> dict[str, Any]:
    today = today or date.today().isoformat()
    returns_summary = summarize_daily_returns(daily_returns)
    today_record = next((item for item in daily_returns if item.get("date") == today), None)
    recent_profit = round(sum(float(item.get("daily_profit") or 0.0) for item in returns_summary["recent"]), 2)
    score = _portfolio_score(portfolio_diagnosis)
    risk_level = _risk_level(portfolio_diagnosis)

    summary = {
        "has_data": bool(daily_returns or fund_pool or watchlist),
        "empty_message": EMPTY_DASHBOARD_MESSAGE,
        "today_profit": float(today_record.get("daily_profit", 0.0)) if today_record else None,
        "cumulative_profit": returns_summary["cumulative_profit"],
        "recent_7_profit": recent_profit,
        "profit_streak": returns_summary["profit_streak"],
        "loss_streak": returns_summary["loss_streak"],
        "holding_count": len(fund_pool),
        "watch_count": len(watchlist),
        "portfolio_score": score,
        "risk_level": risk_level,
    }
    summary["ai_summary"] = ai_dashboard_summary(summary)
    return summary


def ai_dashboard_summary(summary: dict[str, Any]) -> str:
    if summary["holding_count"] == 0:
        return "先添加基金，FundPilot 会帮你生成组合诊断。"
    if summary["loss_streak"] > 0:
        return "最近表现偏弱，建议先观察风险来源，不要盲目加仓。"
    if summary["profit_streak"] > 0:
        return "近期表现较好，但仍需注意仓位集中风险。"
    score = summary.get("portfolio_score")
    if score is not None and score >= 75:
        return "当前组合结构较清晰，但仍需关注短期波动。"
    if score is not None and score < 60:
        return "当前组合风险偏集中，建议补充更多持仓数据后再判断。"
    return "继续补充持仓和收益记录，组合画像会更清晰。"


def _portfolio_score(portfolio_diagnosis: dict[str, Any] | None) -> int | None:
    if not portfolio_diagnosis or portfolio_diagnosis.get("status") != "ok":
        return None
    return int(portfolio_diagnosis.get("score", 0))


def _risk_level(portfolio_diagnosis: dict[str, Any] | None) -> str:
    if not portfolio_diagnosis or portfolio_diagnosis.get("status") != "ok":
        return "待确认"
    return str(portfolio_diagnosis.get("risk_level") or "待确认")
