from fund_trend.fund_store import apply_pending_confirm_form_reset, reset_form_state, schedule_confirm_form_reset
from fund_trend.screenshot import extract_text_fields


def test_ocr_structured_aliases_from_name_code_line():
    fields = extract_text_fields("华夏人工智能ETF联接D | 021580 当前净值 1.0234 日涨跌幅 +0.32% 持仓金额 400")

    assert fields["基金名称"] == "华夏人工智能ETF联接D"
    assert fields["基金代码"] == "021580"
    assert fields["当前净值"] == "1.0234"
    assert fields["日涨跌幅"] == "+0.32%"
    assert fields["我的持仓金额"] == "400"
    assert fields["fund_name"] == "华夏人工智能ETF联接D"
    assert fields["fund_code"] == "021580"
    assert fields["nav"] == "1.0234"
    assert fields["daily_change"] == "+0.32%"
    assert fields["holding_value"] == "400"


def test_ocr_structured_aliases_from_code_first_line():
    fields = extract_text_fields("015790 永赢高端装备智选混合C 单位净值 1.1010")

    assert fields["基金代码"] == "015790"
    assert fields["基金名称"] == "永赢高端装备智选混合C"
    assert fields["fund_code"] == "015790"
    assert fields["fund_name"] == "永赢高端装备智选混合C"
    assert fields["nav"] == "1.1010"


def test_ocr_failure_keeps_fields_empty_for_manual_input():
    fields = extract_text_fields("")

    assert fields == {}


def test_confirm_form_reset_removes_widget_keys_and_ocr_without_touching_pool():
    state = {
        "fund_pool": [{"name": "已保存基金", "code": "021580"}],
        "confirm_new_1_name": "临时名称",
        "confirm_new_1_code": "123456",
        "confirm_new_1_nav": "1.0",
        "screenshot_analysis": object(),
        "form_version": 3,
    }

    schedule_confirm_form_reset(state, fields={"*"}, clear_ocr=True, focus=True)
    apply_pending_confirm_form_reset(state)

    assert state["fund_pool"] == [{"name": "已保存基金", "code": "021580"}]
    assert "confirm_new_1_name" not in state
    assert "confirm_new_1_code" not in state
    assert "confirm_new_1_nav" not in state
    assert state["screenshot_analysis"] is None
    assert state["focus_confirm_form"] is True
    assert state["form_version"] == 4


def test_reset_form_state_clears_inputs_ocr_and_analysis_state():
    state = {
        "fund_pool": [{"name": "已保存基金", "code": "021580"}],
        "confirm_021580_1_name": "污染值",
        "confirm_021580_1_nav": "错误提示",
        "ocr_result": {"old": True},
        "ai_confirm_result": {"old": True},
        "ocr_temp_fields": {"old": True},
        "screenshot_analysis": object(),
        "analysis_state": {"ready": True, "visible": True, "code": "021580"},
        "form_version": 5,
    }

    reset_form_state(state, clear_ocr=True, clear_analysis_state=True)

    assert state["fund_pool"] == [{"name": "已保存基金", "code": "021580"}]
    assert "confirm_021580_1_name" not in state
    assert "confirm_021580_1_nav" not in state
    assert "ocr_result" not in state
    assert "ai_confirm_result" not in state
    assert "ocr_temp_fields" not in state
    assert state["screenshot_analysis"] is None
    assert state["analysis_state"] == {"ready": False, "visible": False}
    assert state["form_version"] == 6
