from fund_trend.fund_store import (
    apply_pending_selected_code,
    delete_current_runtime_state,
    delete_fund,
    display_value,
    form_seed_value,
    has_analysis_data,
    make_default_pool,
    merge_fund,
    reset_current_fund,
    reset_default_pool,
)


def test_default_pool_has_no_mock_amounts():
    pool = make_default_pool()

    assert len(pool) == 3
    assert all("holding_amount" not in fund for fund in pool)
    assert all("holding_profit" not in fund for fund in pool)
    assert all("holding_return" not in fund for fund in pool)
    assert all(fund.get("is_example") is True for fund in pool)
    assert all(fund.get("data_label") == "示例数据" for fund in pool)
    assert display_value(pool[0].get("holding_amount")) == "待确认"


def test_merge_existing_fund_updates_real_values():
    pool = make_default_pool()
    pool, code = merge_fund(
        pool,
        {
            "name": "华夏人工智能ETF联接D",
            "code": "021580",
            "nav": 1.0234,
            "daily_return": 0.1,
            "return_1m": 2.3,
            "return_3m": 4.5,
            "return_1y": 8.8,
            "holding_amount": 400,
            "holding_profit": 5.79,
            "holding_return": 0.32,
        },
    )

    fund = next(item for item in pool if item["code"] == code)
    assert fund["holding_amount"] == 400
    assert fund["holding_profit"] == 5.79
    assert fund["holding_return"] == 0.32
    assert fund["confirmed"] is True
    assert has_analysis_data(fund) is True


def test_reset_current_fund_clears_amount_and_analysis():
    pool = make_default_pool()
    pool, code = merge_fund(
        pool,
        {
            "name": "华夏人工智能ETF联接D",
            "code": "021580",
            "holding_amount": 400,
            "holding_profit": 5.79,
            "holding_return": 0.32,
            "nav": 1.0,
            "trend_score": 70,
            "risk_score": 40,
            "action": "继续持有",
        },
    )

    reset_pool = reset_current_fund(pool, code)
    fund = next(item for item in reset_pool if item["code"] == code)

    assert fund.get("holding_amount") is None
    assert fund.get("holding_profit") is None
    assert fund.get("holding_return") is None
    assert fund.get("nav") is None
    assert fund.get("trend_score") is None
    assert fund.get("risk_score") is None
    assert fund.get("action") is None
    assert fund.get("confirmed") is None


def test_reset_default_pool_removes_extra_fund_and_clears_data():
    pool = make_default_pool()
    pool, _ = merge_fund(pool, {"name": "新基金", "code": "123456", "holding_amount": 100})

    reset_pool = reset_default_pool()

    assert [fund["code"] for fund in reset_pool] == ["021580", "006502", "015790"]
    assert all("holding_amount" not in fund for fund in reset_pool)
    assert all(fund.get("is_example") is True for fund in reset_pool)


def test_form_seed_uses_selected_fund_existing_fields():
    fund = {
        "name": "华夏人工智能ETF联接D",
        "code": "021580",
        "nav": 1.0234,
        "holding_amount": 400,
        "daily_return": 0.32,
        "holding_profit": 5.79,
        "return_1m": 3.2,
        "return_3m": 5.4,
        "return_1y": 8.8,
    }

    assert form_seed_value(fund, {}, "当前净值", "nav") == "1.0234"
    assert form_seed_value(fund, {}, "我的持仓金额", "holding_amount") == "400"
    assert form_seed_value(fund, {}, "日涨跌幅", "daily_return") == "0.32"
    assert form_seed_value(fund, {}, "我的持仓收益", "holding_profit") == "5.79"


def test_form_seed_does_not_leak_previous_fund_values_when_switching():
    first = {"code": "021580", "nav": 1.0234, "holding_amount": 400}
    second = {"code": "006502", "holding_profit": 2.5}

    assert form_seed_value(first, {}, "当前净值", "nav") == "1.0234"
    assert form_seed_value(second, {}, "当前净值", "nav") == ""
    assert form_seed_value(second, {}, "我的持仓金额", "holding_amount") == ""
    assert form_seed_value(second, {}, "我的持仓收益", "holding_profit") == "2.5"


def test_delete_fund_removes_user_added_fund():
    pool = make_default_pool()
    pool, _ = merge_fund(pool, {"name": "用户新增基金", "code": "123456", "holding_amount": 500})

    pool = delete_fund(pool, "123456")

    assert [fund["code"] for fund in pool] == ["021580", "006502", "015790"]


def test_delete_current_runtime_state_switches_selected_code_to_default():
    state = {
        "fund_pool": make_default_pool(),
        "selected_code": "123456",
        "screenshot_analysis": object(),
        "analysis_result": {"old": True},
        "ocr_result": {"old": True},
        "ai_confirm_result": {"old": True},
        "selected_fund": {"old": True},
        "form_version": 1,
    }
    state["fund_pool"], _ = merge_fund(state["fund_pool"], {"name": "用户新增基金", "code": "123456"})

    delete_current_runtime_state(state, "123456")

    assert [fund["code"] for fund in state["fund_pool"]] == ["021580", "006502", "015790"]
    assert state["pending_selected_code"] == "021580"
    apply_pending_selected_code(state)
    assert state["selected_code"] == "021580"
    assert state["screenshot_analysis"] is None
    assert "analysis_result" not in state
    assert "ocr_result" not in state
    assert "ai_confirm_result" not in state
    assert "selected_fund" not in state
    assert state["form_version"] == 2


def test_delete_current_runtime_state_sets_pending_none_when_pool_empty():
    state = {
        "fund_pool": [{"name": "临时基金", "code": "123456"}],
        "selected_code": "123456",
        "form_version": 0,
    }

    delete_current_runtime_state(state, "123456")

    assert state["fund_pool"] == []
    assert state["pending_selected_code"] is None
    apply_pending_selected_code(state)
    assert state["selected_code"] is None


def test_apply_pending_selected_code_keeps_current_selection_when_no_pending():
    state = {"fund_pool": make_default_pool(), "selected_code": "006502"}

    apply_pending_selected_code(state)

    assert state["selected_code"] == "006502"
