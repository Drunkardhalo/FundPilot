from copy import deepcopy

from fund_trend.analyzer import analyze_fund
from fund_trend.defaults import DEFAULT_FUNDS
from fund_trend.fund_store import (
    ANALYSIS_FIELDS,
    DATA_INSUFFICIENT_MESSAGE,
    DATA_FIELDS,
    apply_pending_selected_code,
    apply_analysis,
    clear_analysis,
    delete_current_runtime_state,
    form_seed_value,
    has_analysis_data,
    make_default_pool,
    merge_fund,
    reset_current_runtime_state,
    reset_default_runtime_state,
)
from fund_trend.presentation import SCRIPT_INSUFFICIENT_MESSAGE, build_risk_warnings, build_script_cards
from fund_trend.screenshot import extract_text_fields


def build_fund_input_from_state(fund):
    from fund_trend.analyzer import FundInput

    nav = fund.get("nav") or 1.0
    return FundInput(
        name=fund["name"],
        code=fund["code"],
        nav=nav,
        daily_return=fund.get("daily_return") or 0.0,
        return_1m=fund.get("return_1m") or 0.0,
        return_3m=fund.get("return_3m") or 0.0,
        return_1y=fund.get("return_1y") or 0.0,
        holding_amount=fund.get("holding_amount") or 0.0,
        holding_profit=fund.get("holding_profit") or 0.0,
        holding_return=fund.get("holding_return") or 0.0,
        latest_high=fund.get("latest_high") or nav * 1.08,
        previous_high=fund.get("previous_high") or nav * 1.03,
        latest_low=fund.get("latest_low") or nav * 0.98,
        previous_low=fund.get("previous_low") or nav * 0.95,
        ma_deviation=fund.get("ma_deviation") or 0.0,
        acceleration=fund.get("acceleration") or 0.0,
        pullback_to_support=bool(fund.get("pullback_to_support", False)),
        theme_heat=fund.get("theme_heat") or 50,
        created_new_high=bool(fund.get("created_new_high", False)),
        high_pullback=bool(fund.get("high_pullback", False)),
        updated_at=fund.get("updated_at", ""),
    )


def test_default_funds_do_not_contain_mock_amount_or_zero_return():
    assert len(DEFAULT_FUNDS) == 3
    for fund in DEFAULT_FUNDS:
        assert fund.keys() <= {"name", "code", "theme", "theme_heat", "is_example", "data_label"}
        assert fund["is_example"] is True
        assert fund["data_label"] == "示例数据"
        assert "holding_amount" not in fund
        assert "holding_profit" not in fund
        assert "holding_return" not in fund
        assert "nav" not in fund


def test_ai_recognition_result_does_not_directly_mutate_fund_pool():
    pool = make_default_pool()
    before = deepcopy(pool)

    extracted = extract_text_fields(
        "华夏人工智能ETF联接D 021580 当前净值 1.0234 "
        "日涨跌幅 +0.2% 近1月 +3.1% 近3月 +5.2% 近1年 +9.8% "
        "持仓金额 400 持仓收益 5.79 收益率 +0.32%"
    )

    assert extracted["基金代码"] == "021580"
    assert extracted["我的持仓金额"] == "400"
    assert pool == before


def test_confirm_import_updates_existing_fund_pool_record():
    pool = make_default_pool()
    incoming = {
        "name": "华夏人工智能ETF联接D",
        "code": "021580",
        "nav": 1.0234,
        "daily_return": 0.2,
        "return_1m": 3.1,
        "return_3m": 5.2,
        "return_1y": 9.8,
        "holding_amount": 400,
        "holding_profit": 5.79,
        "holding_return": 0.32,
        "updated_at": "2026-06-16 15:30",
    }

    pool, code = merge_fund(pool, incoming)
    fund = next(item for item in pool if item["code"] == code)

    assert len(pool) == 3
    assert fund["holding_amount"] == 400
    assert fund["holding_profit"] == 5.79
    assert fund["holding_return"] == 0.32
    assert fund["nav"] == 1.0234


def test_missing_nav_or_returns_keeps_analysis_insufficient_and_clears_old_analysis():
    pool = make_default_pool()
    pool, code = merge_fund(
        pool,
        {
            "name": "华夏人工智能ETF联接D",
            "code": "021580",
            "holding_amount": 400,
            "trend_score": 80,
            "risk_score": 35,
            "action": "继续持有",
        },
    )
    fund = next(item for item in pool if item["code"] == code)

    assert has_analysis_data(fund) is False
    assert DATA_INSUFFICIENT_MESSAGE == "数据不足，需补充净值或涨跌幅后再分析。"

    pool = clear_analysis(pool, code)
    fund = next(item for item in pool if item["code"] == code)
    for field in ANALYSIS_FIELDS:
        assert field not in fund


def test_reset_current_runtime_state_clears_session_state_without_stale_data():
    state = {
        "fund_pool": make_default_pool(),
        "selected_code": "021580",
        "screenshot_analysis": object(),
        "analysis_result": {"old": True},
        "ocr_result": {"old": True},
        "ai_confirm_result": {"old": True},
        "selected_fund": {"old": True},
        "form_version": 2,
    }
    state["fund_pool"], code = merge_fund(
        state["fund_pool"],
        {
            "name": "华夏人工智能ETF联接D",
            "code": "021580",
            "nav": 1.02,
            "daily_return": 0.1,
            "return_1m": 1.0,
            "return_3m": 2.0,
            "return_1y": 3.0,
            "holding_amount": 400,
            "holding_profit": 5.79,
            "holding_return": 0.32,
            "trend_score": 70,
            "risk_score": 40,
            "action": "继续持有",
            "updated_at": "2026-06-16 15:30",
        },
    )

    reset_current_runtime_state(state, code)
    fund = next(item for item in state["fund_pool"] if item["code"] == code)

    for field in DATA_FIELDS | ANALYSIS_FIELDS:
        assert field not in fund
    assert state["screenshot_analysis"] is None
    assert "analysis_result" not in state
    assert "ocr_result" not in state
    assert "ai_confirm_result" not in state
    assert "selected_fund" not in state
    assert state["form_version"] == 3
    assert state["notice"] == "已重置当前基金"


def test_reset_default_runtime_state_restores_defaults_and_removes_extra_funds():
    state = {
        "fund_pool": make_default_pool(),
        "selected_code": "123456",
        "screenshot_analysis": object(),
        "analysis_result": {"old": True},
        "ocr_result": {"old": True},
        "ai_confirm_result": {"old": True},
        "selected_fund": {"old": True},
        "form_version": 4,
    }
    state["fund_pool"], _ = merge_fund(state["fund_pool"], {"name": "新基金", "code": "123456", "holding_amount": 100})

    reset_default_runtime_state(state)

    assert state["fund_pool"] == make_default_pool()
    assert [fund["code"] for fund in state["fund_pool"]] == ["021580", "006502", "015790"]
    assert state["pending_selected_code"] == "021580"
    apply_pending_selected_code(state)
    assert state["selected_code"] == "021580"
    assert state["screenshot_analysis"] is None
    assert "analysis_result" not in state
    assert "ocr_result" not in state
    assert "ai_confirm_result" not in state
    assert "selected_fund" not in state
    assert state["form_version"] == 5
    assert state["notice"] == "已载入示例基金池"


def test_reset_default_runtime_state_prevents_extra_fund_from_returning_via_old_session_fields():
    state = {
        "fund_pool": make_default_pool(),
        "selected_code": "123456",
        "selected_fund": {"name": "旧新增基金", "code": "123456", "holding_amount": 999},
        "ai_confirm_result": {"name": "旧新增基金", "code": "123456"},
        "ocr_result": {"基金代码": "123456"},
        "analysis_result": {"trend_score": 88},
        "form_version": 0,
    }
    state["fund_pool"], _ = merge_fund(state["fund_pool"], {"name": "旧新增基金", "code": "123456", "holding_amount": 999})

    reset_default_runtime_state(state)

    assert [fund["code"] for fund in state["fund_pool"]] == ["021580", "006502", "015790"]
    assert "123456" not in [fund["code"] for fund in state["fund_pool"]]
    assert "selected_fund" not in state
    assert "ai_confirm_result" not in state
    assert "ocr_result" not in state
    assert "analysis_result" not in state


def test_delete_current_default_fund_keeps_selected_code_valid():
    state = {"fund_pool": make_default_pool(), "selected_code": "021580", "form_version": 0}

    delete_current_runtime_state(state, "021580")

    assert "021580" not in [fund["code"] for fund in state["fund_pool"]]
    assert state["pending_selected_code"] == "006502"
    apply_pending_selected_code(state)
    assert state["selected_code"] == "006502"
    assert any(fund["code"] == state["selected_code"] for fund in state["fund_pool"])


def test_confirm_import_uses_pending_selected_code_for_next_render():
    state = {"fund_pool": make_default_pool(), "selected_code": "021580", "form_version": 0}
    state["fund_pool"], imported_code = merge_fund(state["fund_pool"], {"name": "新增基金", "code": "123456"})
    state["pending_selected_code"] = imported_code
    state["form_version"] += 1

    assert state["selected_code"] == "021580"
    apply_pending_selected_code(state)
    assert state["selected_code"] == "123456"
    assert "pending_selected_code" not in state


def test_selected_fund_form_values_are_loaded_from_fund_pool_after_import():
    pool = make_default_pool()
    pool, _ = merge_fund(
        pool,
        {
            "name": "华夏人工智能ETF联接D",
            "code": "021580",
            "nav": 1.2345,
            "daily_return": -0.4,
            "return_1m": 3.2,
            "return_3m": 5.6,
            "return_1y": 9.1,
            "holding_amount": 400,
            "holding_profit": 5.79,
            "holding_return": 0.32,
        },
    )
    selected = next(fund for fund in pool if fund["code"] == "021580")

    assert form_seed_value(selected, {}, "当前净值", "nav") == "1.2345"
    assert form_seed_value(selected, {}, "日涨跌幅", "daily_return") == "-0.4"
    assert form_seed_value(selected, {}, "近1月涨跌幅", "return_1m") == "3.2"
    assert form_seed_value(selected, {}, "近3月涨跌幅", "return_3m") == "5.6"
    assert form_seed_value(selected, {}, "近1年涨跌幅", "return_1y") == "9.1"
    assert form_seed_value(selected, {}, "我的持仓金额", "holding_amount") == "400"
    assert form_seed_value(selected, {}, "我的持仓收益", "holding_profit") == "5.79"
    assert form_seed_value(selected, {}, "我的持仓收益率", "holding_return") == "0.32"


def test_editing_position_recalculates_trend_analysis_fields():
    pool = make_default_pool()
    base = {
        "name": "华夏人工智能ETF联接D",
        "code": "021580",
        "nav": 1.0,
        "daily_return": 0.1,
        "return_1m": 2.0,
        "return_3m": 4.0,
        "return_1y": 8.0,
        "holding_amount": 400,
        "holding_profit": 5.79,
        "holding_return": 0.32,
        "theme_heat": 82,
    }
    pool, code = merge_fund(pool, base)
    fund = next(item for item in pool if item["code"] == code)
    first_analysis = analyze_fund(build_fund_input_from_state(fund))
    pool = apply_analysis(
        pool,
        code,
        {
            "trend_score": first_analysis.trend_score,
            "risk_score": first_analysis.risk_score,
            "up_probability": first_analysis.up_probability,
            "action": first_analysis.action,
        },
    )

    edited = dict(base)
    edited.update({"return_1m": 16.0, "return_3m": 25.0, "holding_return": 14.0, "ma_deviation": 12.0, "acceleration": 7.0})
    pool, code = merge_fund(pool, edited)
    fund = next(item for item in pool if item["code"] == code)
    second_analysis = analyze_fund(build_fund_input_from_state(fund))
    pool = apply_analysis(
        pool,
        code,
        {
            "trend_score": second_analysis.trend_score,
            "risk_score": second_analysis.risk_score,
            "up_probability": second_analysis.up_probability,
            "action": second_analysis.action,
        },
    )
    fund = next(item for item in pool if item["code"] == code)

    assert second_analysis.risk_score != first_analysis.risk_score
    assert fund["risk_score"] == second_analysis.risk_score
    assert fund["action"] == second_analysis.action


def test_risk_warnings_are_limited_to_unique_categories():
    fund = {
        "name": "测试基金",
        "code": "000000",
        "nav": 1.0,
        "daily_return": -1.2,
        "return_1m": -5.0,
        "return_3m": -8.0,
        "return_1y": 3.0,
        "latest_high": 1.02,
        "previous_high": 1.08,
        "latest_low": 0.92,
        "previous_low": 0.96,
        "ma_deviation": 11.0,
        "holding_return": 12.0,
        "theme_heat": 85,
    }
    analysis = analyze_fund(build_fund_input_from_state(fund))

    warnings = build_risk_warnings(fund, analysis)
    categories = [item["category"] for item in warnings]

    assert len(warnings) <= 3
    assert len(categories) == len(set(categories))


def test_data_insufficient_scripts_show_insufficient_message():
    cards = build_script_cards({"name": "只填名称", "code": "123456"}, None)

    assert len(cards) == 3
    assert all(card["body"] == SCRIPT_INSUFFICIENT_MESSAGE for card in cards)
    assert all("关键字段缺失" in card["basis"] for card in cards)


def test_name_and_code_only_can_create_fund_with_pending_fields():
    pool = []
    pool, code = merge_fund(pool, {"name": "用户第一只基金", "code": "123456"})
    fund = next(item for item in pool if item["code"] == code)

    assert fund["name"] == "用户第一只基金"
    assert fund["code"] == "123456"
    assert fund.get("holding_amount") is None
    assert fund.get("nav") is None
    assert has_analysis_data(fund) is False
