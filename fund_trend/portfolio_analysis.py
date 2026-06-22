from __future__ import annotations

from collections import defaultdict
from typing import Any

from fund_trend.fund_store import parse_optional_float


INSUFFICIENT_PORTFOLIO_MESSAGE = "数据不足，建议补充基金主题、持仓金额、涨跌幅后再诊断。"
REQUIRED_DATA_LABELS = {
    "holding_amount": "持仓金额",
    "daily_return": "日涨跌幅",
    "theme": "主题分类",
    "nav": "当前净值",
    "latest_high": "近期高低点",
}
GROWTH_THEMES = {"AI", "人工智能", "半导体", "集成电路", "算力", "医疗", "港股科技", "美股科技", "高端装备", "科技"}
DEFENSIVE_THEMES = {"红利", "债券", "宽基", "宽基指数", "沪深300", "中证A500", "指数"}


def diagnose_portfolio(fund_pool: list[dict[str, Any]], profile: dict[str, Any] | None = None) -> dict[str, Any]:
    valid_funds = _valid_funds(fund_pool)
    if not valid_funds:
        missing_fields = missing_portfolio_fields(fund_pool)
        return {
            "status": "insufficient",
            "message": INSUFFICIENT_PORTFOLIO_MESSAGE,
            "missing_fields": missing_fields,
            "next_data_needed": missing_fields,
        }

    total_amount = sum(item["amount"] for item in valid_funds)
    theme_weights = _theme_weights(valid_funds, total_amount)
    growth_weight = sum(weight for theme, weight in theme_weights.items() if _theme_group(theme) == "growth")
    defensive_weight = sum(weight for theme, weight in theme_weights.items() if _theme_group(theme) == "defensive")
    max_theme = max(theme_weights.items(), key=lambda item: item[1])

    risk_preference = (profile or {}).get("risk_preference", "")
    horizon = (profile or {}).get("horizon", "")
    max_drawdown = (profile or {}).get("max_drawdown", "")

    issues: list[str] = []
    strengths: list[str] = []
    risk_sources: list[str] = []

    if risk_preference == "稳健" and growth_weight >= 55:
        issues.append("当前组合和稳健画像不完全匹配，高波动赛道占比偏高。")
        risk_sources.append("画像与组合波动不匹配")
        profile_match = "偏弱"
    else:
        profile_match = "较匹配"
    if horizon == "短线：1个月内" and growth_weight >= 60:
        issues.append("短线周期叠加高波动主题，回撤体验可能较强。")
        profile_match = "需谨慎观察"
    if max_drawdown == "5%" and growth_weight >= 45:
        issues.append("可接受回撤较低，当前成长仓位需要更严格观察线。")
        profile_match = "需降低波动"

    if max_theme[1] >= 65:
        issues.append(f"{max_theme[0]}主题占比约 {max_theme[1]:.0f}%，集中度偏高。")
        risk_sources.append("单一主题集中度较高")
    else:
        strengths.append("主题分布没有明显单一集中。")

    if growth_weight >= 70:
        issues.append("成长/高波动主题占比较高，组合波动可能放大。")
        risk_sources.append("成长主题占比偏高")
    elif defensive_weight >= 35:
        strengths.append("组合中包含一定防守资产，有助于平滑波动。")

    if defensive_weight < 20:
        issues.append("宽基、红利或债券等稳定资产占比较低。")
        risk_sources.append("防守资产不足")

    if not strengths:
        strengths.append("已有持仓数据可用于持续跟踪组合结构。")
    if len(strengths) < 2 and total_amount > 0:
        strengths.append("持仓金额已记录，后续可用每日收益继续校准风险。")
    if not issues:
        issues.append("暂未发现显著集中风险，但仍需持续更新涨跌幅和收益记录。")

    score = 82
    score -= max(0, max_theme[1] - 50) * 0.45
    score -= max(0, growth_weight - 60) * 0.38
    score -= 12 if defensive_weight < 15 else 0
    score -= 12 if risk_preference == "稳健" and growth_weight >= 55 else 0
    score = int(round(max(0, min(100, score))))

    risk_level = "高" if score < 55 or growth_weight >= 75 else "中" if score < 75 or growth_weight >= 55 else "低"
    portfolio_type = _portfolio_type(growth_weight, defensive_weight)

    return {
        "status": "ok",
        "score": score,
        "portfolio_type": portfolio_type,
        "strengths": strengths[:3],
        "issues": issues[:3],
        "risk_level": risk_level,
        "summary": _summary(score, portfolio_type, risk_level),
        "theme_weights": theme_weights,
        "growth_weight": round(growth_weight, 1),
        "defensive_weight": round(defensive_weight, 1),
        "risk_sources": risk_sources[:3] or ["需要继续观察净值和收益变化"],
        "profile_match": profile_match,
        "next_data_needed": next_data_needed(fund_pool),
        "optimization_directions": build_optimization_directions(growth_weight, defensive_weight, max_theme[0], profile),
        "ratio_example": build_ratio_example(profile),
    }


def missing_portfolio_fields(fund_pool: list[dict[str, Any]]) -> list[str]:
    if not fund_pool:
        return list(REQUIRED_DATA_LABELS.values())

    missing: set[str] = set()
    for fund in fund_pool:
        if parse_optional_float(fund.get("holding_amount")) is None:
            missing.add(REQUIRED_DATA_LABELS["holding_amount"])
        if parse_optional_float(fund.get("daily_return")) is None:
            missing.add(REQUIRED_DATA_LABELS["daily_return"])
        if not _theme_of(fund):
            missing.add(REQUIRED_DATA_LABELS["theme"])
        if parse_optional_float(fund.get("nav")) is None:
            missing.add(REQUIRED_DATA_LABELS["nav"])
        if parse_optional_float(fund.get("latest_high")) is None or parse_optional_float(fund.get("latest_low")) is None:
            missing.add(REQUIRED_DATA_LABELS["latest_high"])
    ordered = [label for label in REQUIRED_DATA_LABELS.values() if label in missing]
    return ordered or list(REQUIRED_DATA_LABELS.values())


def next_data_needed(fund_pool: list[dict[str, Any]]) -> list[str]:
    missing = missing_portfolio_fields(fund_pool)
    return missing[:5] if missing else ["持续补充每日收益记录", "补充近期高低点用于结构判断"]


def build_optimization_directions(
    growth_weight: float, defensive_weight: float, max_theme: str, profile: dict[str, Any] | None = None
) -> list[str]:
    directions: list[str] = []
    if growth_weight >= 60:
        directions.append("保留成长仓位观察价值，但降低单一高波动主题集中度。")
    if defensive_weight < 25:
        directions.append("可研究增加宽基指数、红利或债券方向，用于提高组合稳定性。")
    if max_theme:
        directions.append(f"对{max_theme}相关基金设置观察线，避免情绪波动时仓位失衡。")
    if (profile or {}).get("horizon") == "长线：1年以上":
        directions.append("长线画像可更重视宽基和核心资产的长期跟踪。")
    if not directions:
        directions.append("继续记录每日收益，观察组合是否稳定贴合画像。")
    return directions[:4]


def build_ratio_example(profile: dict[str, Any] | None = None) -> str:
    risk_preference = (profile or {}).get("risk_preference", "")
    if risk_preference == "稳健":
        return "结构参考：宽基/红利 50% + 债券 30% + 成长主题 20%。仅作结构参考，不代表具体投资建议。"
    if risk_preference == "激进":
        return "结构参考：成长主题 50% + 宽基 30% + 红利/债券 20%。仅作结构参考，不代表具体投资建议。"
    return "结构参考：宽基 40% + 成长主题 35% + 红利/债券 25%。仅作结构参考，不代表具体投资建议。"


def _valid_funds(fund_pool: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for fund in fund_pool:
        amount = parse_optional_float(fund.get("holding_amount"))
        theme = _theme_of(fund)
        has_return = any(parse_optional_float(fund.get(field)) is not None for field in ("daily_return", "return_1m", "return_3m", "return_1y"))
        if amount is None or amount <= 0 or not theme or not has_return:
            continue
        result.append({"fund": fund, "amount": amount, "theme": theme})
    return result


def _theme_weights(valid_funds: list[dict[str, Any]], total_amount: float) -> dict[str, float]:
    theme_amounts: dict[str, float] = defaultdict(float)
    for item in valid_funds:
        theme_amounts[item["theme"]] += item["amount"]
    return {theme: round(amount / total_amount * 100, 1) for theme, amount in theme_amounts.items() if total_amount > 0}


def _theme_of(fund: dict[str, Any]) -> str:
    theme = str(fund.get("theme") or fund.get("category") or "").strip()
    if theme:
        return theme
    name = str(fund.get("name") or "")
    for keyword in GROWTH_THEMES | DEFENSIVE_THEMES:
        if keyword in name:
            return keyword
    return ""


def _theme_group(theme: str) -> str:
    if any(keyword in theme for keyword in GROWTH_THEMES):
        return "growth"
    if any(keyword in theme for keyword in DEFENSIVE_THEMES):
        return "defensive"
    return "other"


def _portfolio_type(growth_weight: float, defensive_weight: float) -> str:
    if growth_weight >= 70:
        return "成长主题集中型"
    if defensive_weight >= 45:
        return "防守稳健型"
    if growth_weight >= 45 and defensive_weight >= 20:
        return "成长防守平衡型"
    return "主题观察型"


def _summary(score: int, portfolio_type: str, risk_level: str) -> str:
    if score >= 75:
        return f"当前组合偏{portfolio_type}，风险等级{risk_level}，结构相对可控但仍需持续记录。"
    if score >= 55:
        return f"当前组合为{portfolio_type}，风险等级{risk_level}，主要需要降低集中度或补足稳定资产。"
    return f"当前组合集中度和波动风险偏高，风险等级{risk_level}，适合先做结构复盘。"
