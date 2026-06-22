from fund_trend.analyzer import FundInput, analyze_fund
from fund_trend.prediction_modes import build_prediction_view


def make_input(**overrides):
    data = dict(
        name="测试基金",
        code="000000",
        nav=1.0,
        daily_return=0.6,
        return_1m=5.0,
        return_3m=9.0,
        return_1y=12.0,
        holding_amount=10000.0,
        holding_profit=300.0,
        holding_return=3.0,
        latest_high=1.08,
        previous_high=1.02,
        latest_low=0.98,
        previous_low=0.94,
        ma_deviation=3.0,
        acceleration=1.0,
        pullback_to_support=True,
        theme_heat=72,
    )
    data.update(overrides)
    return FundInput(**data)


def test_strong_trend_pullback_can_suggest_small_add_or_hold():
    result = analyze_fund(make_input(return_1m=12, return_3m=24, acceleration=3, theme_heat=82))

    assert result.trend_state == "强趋势"
    assert result.trend_score >= 68
    assert result.action in {"小额加仓", "继续持有"}
    assert result.structure_flags["高点抬高"] is True
    assert result.structure_flags["低点抬高"] is True
    assert result.structure_flags["主题热度高"] is True


def test_lower_low_and_lower_high_reduce_trend():
    result = analyze_fund(
        make_input(
            daily_return=-2,
            return_1m=-8,
            return_3m=-12,
            latest_high=0.98,
            previous_high=1.05,
            latest_low=0.86,
            previous_low=0.92,
            pullback_to_support=False,
            theme_heat=35,
        )
    )

    assert result.trend_state == "下跌趋势"
    assert result.structure_flags["lower low"] is True
    assert result.structure_flags["lower high"] is True
    assert result.down_probability >= result.up_probability


def test_high_acceleration_and_far_from_ma_warns_against_chasing():
    result = analyze_fund(
        make_input(
            return_1m=16,
            return_3m=25,
            holding_return=14,
            holding_profit=1400,
            ma_deviation=12,
            acceleration=7,
            pullback_to_support=False,
            created_new_high=True,
        )
    )

    assert result.risk_score >= 68
    assert result.structure_flags["高位加速"] is True
    assert result.structure_flags["远离均线"] is True
    assert result.action in {"建议不追高", "止盈一部分"}


def test_negative_ma_deviation_and_acceleration_are_supported():
    result = analyze_fund(
        make_input(
            daily_return=-1.4,
            return_1m=-3,
            ma_deviation=-6.5,
            acceleration=-2.7,
            latest_low=0.93,
            previous_low=0.95,
        )
    )

    assert 0 <= result.trend_score <= 100
    assert 0 <= result.risk_score <= 100
    assert result.structure_flags["lower low"] is True


def test_prediction_modes_have_different_action_biases():
    fund = {
        "theme_heat": 85,
        "created_new_high": True,
        "pullback_to_support": False,
        "ma_deviation": 12,
        "acceleration": 7,
    }
    result = analyze_fund(
        make_input(
            return_1m=16,
            return_3m=25,
            holding_return=14,
            ma_deviation=12,
            acceleration=7,
            pullback_to_support=False,
            created_new_high=True,
            theme_heat=85,
        )
    )

    conservative = build_prediction_view(result, fund, mode="保守")
    balanced = build_prediction_view(result, fund, mode="平衡")
    aggressive = build_prediction_view(result, fund, mode="激进")

    assert conservative.action_bias != aggressive.action_bias
    assert conservative.mode == "保守"
    assert balanced.mode == "平衡"
    assert aggressive.mode == "激进"
    assert aggressive.up_probability >= conservative.up_probability


def test_aggressive_prediction_mode_avoids_forbidden_promises():
    result = analyze_fund(make_input(return_1m=18, return_3m=30, created_new_high=True, theme_heat=90))
    view = build_prediction_view(
        result,
        {"theme_heat": 90, "created_new_high": True, "acceleration": 5},
        mode="激进",
    )
    rendered = str(view)

    assert "保证上涨" not in rendered
    assert "稳赚" not in rendered
    assert "重仓买入" not in rendered
