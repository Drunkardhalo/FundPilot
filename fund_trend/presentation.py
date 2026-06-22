from __future__ import annotations

from typing import Any

from fund_trend.analyzer import TrendAnalysis
from fund_trend.fund_store import has_analysis_data, parse_optional_float, parse_optional_int


SCRIPT_INSUFFICIENT_MESSAGE = "数据不足，需补充净值、涨跌幅和近期高低点后再判断。"
SCRIPT_EXPLANATION = "系统根据主题热度、日涨跌幅、近1月/3月/1年表现、最近高低点结构和持仓盈亏，生成三种可能走势，不代表真实预测。"


def build_script_cards(fund: dict[str, Any] | None, analysis: TrendAnalysis | None) -> list[dict[str, str]]:
    titles = ["乐观", "中性", "悲观"]
    if analysis is None or not fund or _missing_structure(fund):
        return [
            {
                "title": title,
                "body": SCRIPT_INSUFFICIENT_MESSAGE,
                "basis": "关键字段缺失，暂不做方向判断。",
            }
            for title in titles
        ]

    bases = {
        "乐观": _optimistic_basis(fund, analysis),
        "中性": _neutral_basis(fund, analysis),
        "悲观": _pessimistic_basis(fund, analysis),
    }
    return [
        {
            "title": title,
            "body": analysis.one_week_scripts.get(title, SCRIPT_INSUFFICIENT_MESSAGE),
            "basis": bases[title],
        }
        for title in titles
    ]


def build_risk_warnings(fund: dict[str, Any] | None, analysis: TrendAnalysis | None) -> list[dict[str, str]]:
    warnings: list[dict[str, str]] = []

    if fund is None or analysis is None or not has_analysis_data(fund):
        warnings.append(
            {
                "category": "数据风险",
                "text": "数据风险：关键净值或涨跌幅缺失，当前评分和剧本只能作为占位观察。",
            }
        )

    if fund is None:
        return warnings[:3]

    ma_deviation = parse_optional_float(fund.get("ma_deviation"))
    holding_return = parse_optional_float(fund.get("holding_return"))
    theme_heat = parse_optional_int(fund.get("theme_heat"))

    if ma_deviation is not None and abs(ma_deviation) >= 8:
        direction = "上方" if ma_deviation > 0 else "下方"
        warnings.append(
            {
                "category": "估值风险",
                "text": f"估值风险：净值相对均线向{direction}偏离较大，短线回归波动可能放大。",
            }
        )

    if analysis is not None and (
        analysis.structure_flags.get("lower low")
        or analysis.structure_flags.get("lower high")
        or analysis.trend_state == "下跌趋势"
    ):
        warnings.append(
            {
                "category": "趋势风险",
                "text": "趋势风险：高低点结构转弱，若不能重新站回前高，趋势确认度会下降。",
            }
        )

    if holding_return is not None and abs(holding_return) >= 8:
        if holding_return > 0:
            text = "持仓风险：浮盈较高时回撤对账户体验影响更明显，可关注分批止盈纪律。"
        else:
            text = "持仓风险：持仓收益率转负且亏损扩大时，应先控制单只基金仓位。"
        warnings.append({"category": "持仓风险", "text": text})

    if theme_heat is not None and theme_heat >= 80:
        warnings.append(
            {
                "category": "主题热度风险",
                "text": "主题热度风险：赛道热度高会放大弹性，也会放大预期退潮后的回撤。",
            }
        )

    if not warnings:
        warnings.append(
            {
                "category": "趋势风险",
                "text": "趋势风险：暂未触发显著短线风险，但仍需用后续净值确认结构是否延续。",
            }
        )

    return _unique_categories(warnings)[:3]


def _missing_structure(fund: dict[str, Any]) -> bool:
    required = ("nav", "daily_return", "return_1m", "return_3m", "return_1y", "latest_high", "latest_low")
    return any(parse_optional_float(fund.get(field)) is None for field in required)


def _optimistic_basis(fund: dict[str, Any], analysis: TrendAnalysis) -> str:
    reasons: list[str] = []
    if (parse_optional_int(fund.get("theme_heat")) or 0) >= 70:
        reasons.append("主题热度高")
    if (parse_optional_float(fund.get("daily_return")) or 0) > 0:
        reasons.append("短期涨幅为正")
    if _near_recent_high(fund):
        reasons.append("净值靠近近期高点")
    if analysis.structure_flags.get("高点抬高"):
        reasons.append("高点抬高")
    if analysis.structure_flags.get("低点抬高"):
        reasons.append("低点抬高")
    return "、".join(reasons[:3]) or "趋势评分仍有修复空间，等待更多确认信号"


def _neutral_basis(fund: dict[str, Any], analysis: TrendAnalysis) -> str:
    mixed = analysis.up_probability < 45 and analysis.down_probability < 40
    if analysis.trend_state == "震荡" or mixed:
        return "数据存在分歧，暂时以震荡观察为主"
    if analysis.risk_score >= 60:
        return "趋势仍在但风险评分偏高，需要等待回踩质量"
    return "上涨和回撤信号都未明显占优，适合继续观察"


def _pessimistic_basis(fund: dict[str, Any], analysis: TrendAnalysis) -> str:
    reasons: list[str] = []
    if (parse_optional_float(fund.get("daily_return")) or 0) < 0:
        reasons.append("短期跌幅扩大")
    if analysis.structure_flags.get("lower low"):
        reasons.append("低点下移")
    if analysis.structure_flags.get("lower high"):
        reasons.append("高点下移")
    if (parse_optional_float(fund.get("holding_return")) or 0) < 0:
        reasons.append("持仓收益转弱")
    if analysis.structure_flags.get("高位加速"):
        reasons.append("高位加速后回撤风险上升")
    return "、".join(reasons[:3]) or "若突破失败或支撑失效，可能回到箱体下沿"


def _near_recent_high(fund: dict[str, Any]) -> bool:
    nav = parse_optional_float(fund.get("nav"))
    latest_high = parse_optional_float(fund.get("latest_high"))
    if nav is None or latest_high is None or latest_high <= 0:
        return False
    return nav >= latest_high * 0.97


def _unique_categories(warnings: list[dict[str, str]]) -> list[dict[str, str]]:
    seen: set[str] = set()
    result: list[dict[str, str]] = []
    for warning in warnings:
        category = warning["category"]
        if category in seen:
            continue
        seen.add(category)
        result.append(warning)
    return result
