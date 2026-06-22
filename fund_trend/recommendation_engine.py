from __future__ import annotations

from typing import Any

from fund_trend.recommendation_pool import RECOMMENDATION_POOL


FORBIDDEN_WORDS = ("建议买入", "必须买", "保证收益", "稳赢", "稳赚")
DEFENSIVE_CATEGORIES = {"红利", "债券", "宽基指数"}
GROWTH_CATEGORIES = {"AI/算力", "半导体", "美股科技", "港股科技", "医疗"}


def recommend_directions(
    profile: dict[str, Any] | None,
    portfolio_diagnosis: dict[str, Any] | None,
    *,
    limit: int = 3,
) -> list[dict[str, Any]]:
    profile = profile or {}
    diagnosis = portfolio_diagnosis or {}
    risk_preference = profile.get("risk_preference", "")
    horizon = profile.get("horizon", "")
    tracks = set(profile.get("preferred_tracks") or [])
    growth_weight = float(diagnosis.get("growth_weight") or 0.0)
    defensive_weight = float(diagnosis.get("defensive_weight") or 0.0)
    tech_overweight = growth_weight >= 65 or _has_tech_concentration(diagnosis)

    scored: list[tuple[int, dict[str, Any]]] = []
    for candidate in RECOMMENDATION_POOL:
        score = 20
        category = candidate["category"]
        text = " ".join([category, candidate["display_name"], " ".join(candidate.get("example_keywords", []))])
        if risk_preference in candidate.get("suitable_for", []):
            score += 28
        if horizon in candidate.get("suitable_for", []):
            score += 18
        if any(track and track in text for track in tracks):
            score += 24
        if risk_preference == "稳健" and category in DEFENSIVE_CATEGORIES:
            score += 30
        if risk_preference == "激进" and category in GROWTH_CATEGORIES:
            score += 20
        if tech_overweight and category in DEFENSIVE_CATEGORIES:
            score += 35
        if tech_overweight and category in {"AI/算力", "半导体", "港股科技", "美股科技"}:
            score -= 18
        if defensive_weight >= 60 and category in GROWTH_CATEGORIES:
            score += 14
        scored.append((score, candidate))

    scored.sort(key=lambda item: item[0], reverse=True)
    selected = [_sanitize_card(candidate, profile, diagnosis) for _, candidate in scored[:limit]]
    if tech_overweight and not any(item["category"] in DEFENSIVE_CATEGORIES for item in selected):
        defensive = next(candidate for candidate in RECOMMENDATION_POOL if candidate["category"] in DEFENSIVE_CATEGORIES)
        selected[-1] = _sanitize_card(defensive, profile, diagnosis)
    if risk_preference == "激进" and "AI" in tracks and _all_high_volatility(selected):
        defensive = next(candidate for candidate in RECOMMENDATION_POOL if candidate["category"] == "宽基指数")
        selected[-1] = _sanitize_card(defensive, profile, diagnosis)
    return selected[:limit]


def recommendation_is_safe(card: dict[str, Any]) -> bool:
    rendered = str(card)
    return not any(word in rendered for word in FORBIDDEN_WORDS)


def _sanitize_card(candidate: dict[str, Any], profile: dict[str, Any], diagnosis: dict[str, Any]) -> dict[str, Any]:
    card = {
        "display_name": candidate["display_name"],
        "category": candidate["category"],
        "risk_level": candidate["risk_level"],
        "suitable_for": "、".join(candidate.get("suitable_for", [])),
        "fit_reason": _fit_reason(candidate, profile, diagnosis),
        "improves": _improves(candidate, diagnosis),
        "risk_points": "；".join(candidate.get("cons", [])),
        "watch_metrics": _watch_metrics(candidate),
        "trend_summary": candidate["trend_summary"],
        "reason": candidate["reason"],
        "example_keywords": candidate.get("example_keywords", []),
    }
    text = str(card)
    for word in FORBIDDEN_WORDS:
        text = text.replace(word, "可研究")
    return card


def _fit_reason(candidate: dict[str, Any], profile: dict[str, Any], diagnosis: dict[str, Any]) -> str:
    category = candidate["category"]
    risk_preference = profile.get("risk_preference", "")
    tracks = set(profile.get("preferred_tracks") or [])
    if category in DEFENSIVE_CATEGORIES and float(diagnosis.get("growth_weight") or 0) >= 65:
        return "当前科技或成长仓位偏高，该方向可作为降低波动的研究方向。"
    if risk_preference == "稳健" and category in DEFENSIVE_CATEGORIES:
        return "和稳健画像、低回撤目标更匹配，适合进一步观察。"
    if risk_preference == "激进" and category in GROWTH_CATEGORIES:
        return "和激进画像及成长偏好匹配，但需要控制主题波动。"
    if any(track and track in " ".join(candidate.get("example_keywords", [])) for track in tracks):
        return "和你的偏好赛道匹配，可作为后续研究方向。"
    return candidate["reason"]


def _improves(candidate: dict[str, Any], diagnosis: dict[str, Any]) -> str:
    category = candidate["category"]
    if category in DEFENSIVE_CATEGORIES:
        return "可改善组合防守资产不足、单一主题集中或回撤波动偏大的问题。"
    if category in GROWTH_CATEGORIES:
        return "可补充成长弹性，但需要和宽基、红利或债券方向配合观察。"
    return "可作为现有组合之外的补充观察方向。"


def _watch_metrics(candidate: dict[str, Any]) -> str:
    category = candidate["category"]
    if category in DEFENSIVE_CATEGORIES:
        return "观察波动率、回撤幅度、和组合收益的相关性。"
    if category in {"AI/算力", "半导体", "港股科技", "美股科技"}:
        return "观察主题热度、近1月/3月涨跌幅、是否远离均线。"
    return "观察估值修复节奏、近3月表现和回撤控制。"


def _all_high_volatility(cards: list[dict[str, Any]]) -> bool:
    if not cards:
        return False
    return all(card.get("category") in {"AI/算力", "半导体", "美股科技", "港股科技", "医疗"} for card in cards)


def _has_tech_concentration(diagnosis: dict[str, Any]) -> bool:
    weights = diagnosis.get("theme_weights") or {}
    tech_keywords = ("AI", "人工智能", "半导体", "集成电路", "算力", "科技", "医疗")
    return sum(weight for theme, weight in weights.items() if any(keyword in theme for keyword in tech_keywords)) >= 65
