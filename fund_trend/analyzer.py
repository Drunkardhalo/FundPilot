from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class FundInput:
    name: str
    code: str
    nav: float
    daily_return: float
    return_1m: float
    return_3m: float
    return_1y: float
    holding_amount: float
    holding_profit: float
    holding_return: float
    latest_high: float
    previous_high: float
    latest_low: float
    previous_low: float
    ma_deviation: float
    acceleration: float
    pullback_to_support: bool
    theme_heat: int
    created_new_high: bool = False
    high_pullback: bool = False
    updated_at: str = ""


@dataclass(frozen=True)
class TrendAnalysis:
    trend_score: int
    risk_score: int
    up_probability: int
    sideways_probability: int
    down_probability: int
    trend_state: str
    risk_level: str
    action: str
    position_hint: str
    structure_flags: dict[str, bool]
    factor_scores: dict[str, int]
    short_term_view: str
    one_week_scripts: dict[str, str]
    risk_notes: list[str]
    updated_at: str


def _clamp(value: float, low: int = 0, high: int = 100) -> int:
    return int(round(max(low, min(high, value))))


def _factor(value: float, low: float, high: float) -> int:
    if high == low:
        return 50
    return _clamp((value - low) / (high - low) * 100)


def analyze_fund(data: FundInput) -> TrendAnalysis:
    higher_high = data.created_new_high or data.latest_high > data.previous_high
    higher_low = data.latest_low > data.previous_low
    lower_high = data.latest_high < data.previous_high and not data.created_new_high
    lower_low = data.latest_low < data.previous_low
    far_from_ma = abs(data.ma_deviation) >= 8
    high_acceleration = (
        data.return_1m >= 12 and data.acceleration >= 5
    ) or data.high_pullback

    factor_scores = {
        "高点结构": 80 if higher_high else 35 if lower_high else 55,
        "低点结构": 82 if higher_low else 30 if lower_low else 55,
        "近1月涨跌幅": _factor(data.return_1m, -15, 18),
        "近3月涨跌幅": _factor(data.return_3m, -25, 35),
        "近1年涨跌幅": _factor(data.return_1y, -40, 60),
        "均线偏离": _ma_trend_factor(data.ma_deviation),
        "短线加速度": _factor(data.acceleration, -12, 12),
        "回踩支撑": 76 if data.pullback_to_support else 48,
        "高位加速": 34 if high_acceleration else 62,
        "主题热度": _clamp(data.theme_heat),
    }

    weights = {
        "高点结构": 0.13,
        "低点结构": 0.15,
        "近1月涨跌幅": 0.13,
        "近3月涨跌幅": 0.13,
        "近1年涨跌幅": 0.08,
        "均线偏离": 0.10,
        "短线加速度": 0.08,
        "回踩支撑": 0.08,
        "高位加速": 0.05,
        "主题热度": 0.07,
    }
    trend_score = _clamp(sum(factor_scores[k] * weights[k] for k in weights))
    if lower_low and lower_high:
        trend_score = _clamp(trend_score - 12)
    if data.created_new_high and not high_acceleration:
        trend_score = _clamp(trend_score + 5)
    if data.high_pullback:
        trend_score = _clamp(trend_score - 7)

    risk_score = _risk_score(
        data=data,
        lower_low=lower_low,
        lower_high=lower_high,
        far_from_ma=far_from_ma,
        high_acceleration=high_acceleration,
        higher_low=higher_low,
    )

    if trend_score >= 68 and not lower_low:
        trend_state = "强趋势"
    elif trend_score <= 42 or (lower_low and lower_high):
        trend_state = "下跌趋势"
    else:
        trend_state = "震荡"

    risk_level = _risk_level(risk_score)
    up_probability, sideways_probability, down_probability = _probabilities(
        trend_score=trend_score,
        risk_score=risk_score,
        pullback_to_support=data.pullback_to_support,
        high_acceleration=high_acceleration,
        daily_return=data.daily_return,
        lower_low=lower_low,
    )
    action = _choose_action(
        trend_score=trend_score,
        risk_score=risk_score,
        holding_return=data.holding_return,
        ma_deviation=data.ma_deviation,
        pullback_to_support=data.pullback_to_support,
        trend_state=trend_state,
        high_acceleration=high_acceleration,
    )

    return TrendAnalysis(
        trend_score=trend_score,
        risk_score=risk_score,
        up_probability=up_probability,
        sideways_probability=sideways_probability,
        down_probability=down_probability,
        trend_state=trend_state,
        risk_level=risk_level,
        action=action,
        position_hint=_position_hint(action, data),
        structure_flags={
            "高点抬高": higher_high,
            "低点抬高": higher_low,
            "lower high": lower_high,
            "lower low": lower_low,
            "远离均线": far_from_ma,
            "高位加速": high_acceleration,
            "回踩支撑": data.pullback_to_support,
            "主题热度高": data.theme_heat >= 70,
            "创新高": data.created_new_high,
            "高位回调": data.high_pullback,
        },
        factor_scores=factor_scores,
        short_term_view=_short_term_view(
            trend_state=trend_state,
            up=up_probability,
            sideways=sideways_probability,
            down=down_probability,
            high_acceleration=high_acceleration,
            pullback_to_support=data.pullback_to_support,
        ),
        one_week_scripts={
            "乐观": _optimistic_script(trend_state, data.pullback_to_support, data.theme_heat),
            "中性": _neutral_script(trend_state),
            "悲观": _pessimistic_script(lower_low, far_from_ma, data.high_pullback),
        },
        risk_notes=_risk_notes(
            far_from_ma=far_from_ma,
            high_acceleration=high_acceleration,
            lower_low=lower_low,
            lower_high=lower_high,
            holding_return=data.holding_return,
            ma_deviation=data.ma_deviation,
            theme_heat=data.theme_heat,
        ),
        updated_at=data.updated_at or datetime.now().strftime("%Y-%m-%d %H:%M"),
    )


def _ma_trend_factor(ma_deviation: float) -> int:
    if -3 <= ma_deviation <= 5:
        return 72
    if 5 < ma_deviation <= 10:
        return 58
    if ma_deviation > 10:
        return 42
    if -8 <= ma_deviation < -3:
        return 46
    return 32


def _risk_score(
    *,
    data: FundInput,
    lower_low: bool,
    lower_high: bool,
    far_from_ma: bool,
    high_acceleration: bool,
    higher_low: bool,
) -> int:
    risk = 30
    risk += max(data.ma_deviation, 0) * 2.2
    risk += abs(min(data.ma_deviation, 0)) * 1.3
    risk += abs(data.daily_return) * 1.6
    risk += max(data.acceleration, 0) * 1.15
    risk += 17 if high_acceleration else 0
    risk += 13 if lower_low else 0
    risk += 9 if lower_high else 0
    risk += 8 if data.high_pullback else 0
    risk += 5 if data.theme_heat >= 80 else 0
    risk += max(data.holding_return, 0) * 0.45
    risk -= 8 if data.pullback_to_support and data.ma_deviation <= 4 else 0
    risk -= 5 if higher_low and not far_from_ma else 0
    return _clamp(risk)


def _probabilities(
    *,
    trend_score: int,
    risk_score: int,
    pullback_to_support: bool,
    high_acceleration: bool,
    daily_return: float,
    lower_low: bool,
) -> tuple[int, int, int]:
    up = 33 + (trend_score - 50) * 0.45 - max(risk_score - 65, 0) * 0.18
    down = 30 + (50 - trend_score) * 0.38 + max(risk_score - 60, 0) * 0.22
    up += daily_return * 0.7
    down -= daily_return * 0.45
    if pullback_to_support:
        up += 5
        down -= 3
    if high_acceleration:
        up -= 4
        down += 7
    if lower_low:
        up -= 4
        down += 8
    up = max(8, up)
    down = max(8, down)
    sideways = max(12, 100 - up - down)
    total = up + sideways + down
    up_probability = _clamp(up / total * 100)
    sideways_probability = _clamp(sideways / total * 100)
    down_probability = 100 - up_probability - sideways_probability
    return up_probability, sideways_probability, down_probability


def _risk_level(risk_score: int) -> str:
    if risk_score >= 75:
        return "高"
    if risk_score >= 50:
        return "中"
    return "低"


def _choose_action(
    *,
    trend_score: int,
    risk_score: int,
    holding_return: float,
    ma_deviation: float,
    pullback_to_support: bool,
    trend_state: str,
    high_acceleration: bool,
) -> str:
    if risk_score >= 72 and holding_return >= 8:
        return "止盈一部分"
    if risk_score >= 68 and (ma_deviation >= 8 or high_acceleration):
        return "建议不追高"
    if trend_state == "强趋势" and pullback_to_support and risk_score < 62:
        return "小额加仓"
    if trend_score >= 58 and risk_score < 70:
        return "继续持有"
    if trend_state == "震荡" or ma_deviation > 5:
        return "等回调"
    return "继续持有"


def _position_hint(action: str, data: FundInput) -> str:
    base = (
        f"我的持仓金额 {data.holding_amount:,.2f} 元，"
        f"当前收益 {data.holding_profit:,.2f} 元，"
        f"持仓收益率 {data.holding_return:.2f}%。"
    )
    hints = {
        "继续持有": "趋势未明显破坏，保持原仓位并观察支撑位。",
        "小额加仓": "仅适合分批小额试探，避免一次性追入。",
        "等回调": "等待净值靠近支撑或均线后再评估。",
        "止盈一部分": "可考虑锁定部分浮盈，保留底仓观察。",
        "建议不追高": "短线风险偏高，先观察回落质量。",
    }
    return f"{base} {hints[action]}"


def _short_term_view(
    *,
    trend_state: str,
    up: int,
    sideways: int,
    down: int,
    high_acceleration: bool,
    pullback_to_support: bool,
) -> str:
    leader = max((up, "上涨"), (sideways, "震荡"), (down, "下跌"))[1]
    if leader == "上涨":
        view = "1-3天偏向上行，但需要观察是否放量和是否继续抬高低点。"
    elif leader == "下跌":
        view = "1-3天偏防守，若跌破前低或支撑位，短线趋势会进一步转弱。"
    else:
        view = "1-3天更可能震荡，适合等待方向确认。"
    if high_acceleration:
        view += " 当前存在高位加速/回调信号，追高性价比下降。"
    if trend_state == "强趋势" and pullback_to_support:
        view += " 回踩支撑仍有效时，可把支撑位作为观察锚点。"
    return view


def _risk_notes(
    *,
    far_from_ma: bool,
    high_acceleration: bool,
    lower_low: bool,
    lower_high: bool,
    holding_return: float,
    ma_deviation: float,
    theme_heat: int,
) -> list[str]:
    notes: list[str] = []
    if far_from_ma:
        direction = "上方" if ma_deviation > 0 else "下方"
        notes.append(f"净值距离均线{direction}偏离较大，短线波动可能放大。")
    if high_acceleration:
        notes.append("近1月涨幅叠加短线加速度偏高，存在高位加速后的回撤风险。")
    if lower_low or lower_high:
        notes.append("结构出现 lower low / lower high，趋势确认度下降。")
    if holding_return >= 10:
        notes.append("持仓浮盈较高，回撤会更明显影响账户体验。")
    if theme_heat >= 80:
        notes.append("主题热度高会放大弹性，也会放大一致预期退潮时的回撤。")
    if not notes:
        notes.append("未触发显著短线风险，但仍需控制仓位和验证趋势。")
    return notes


def _optimistic_script(trend_state: str, pullback_to_support: bool, theme_heat: int) -> str:
    heat = "主题热度延续，资金承接较强，" if theme_heat >= 70 else ""
    if trend_state == "强趋势" and pullback_to_support:
        return f"{heat}回踩支撑后重新上行，高点继续抬升，适合只做小额分批。"
    if trend_state == "强趋势":
        return f"{heat}趋势延续但需要量价配合，若继续远离均线则不宜追高。"
    return f"{heat}震荡后尝试向上突破，需看到高点和低点同步抬高。"


def _neutral_script(trend_state: str) -> str:
    if trend_state == "强趋势":
        return "强趋势进入休整，净值围绕短期均线震荡，仓位以持有观察为主。"
    if trend_state == "下跌趋势":
        return "下跌趋势暂缓但未反转，等待 lower high 被突破后再提高信心。"
    return "维持箱体震荡，等待成交量或净值突破确认，仓位以观察为主。"


def _pessimistic_script(lower_low: bool, far_from_ma: bool, high_pullback: bool) -> str:
    if lower_low:
        return "跌破前低后形成 lower low，短线可能进入防守阶段。"
    if high_pullback:
        return "创新高后承接不足，若回调放大，可能回到前一震荡平台。"
    if far_from_ma:
        return "偏离均线后回归，若支撑失效可能快速回吐近期涨幅。"
    return "突破失败后回到箱体下沿，先降低加仓频率。"
