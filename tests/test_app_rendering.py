from streamlit.testing.v1 import AppTest
from fund_trend.fund_pool_store import save_fund_pool


def _use_temp_storage(app, tmp_path):
    app.session_state["fund_pool_path_override"] = str(tmp_path / "fund_pool.json")
    app.session_state["user_memory_path_override"] = str(tmp_path / "user_memory.json")


def _ok_market_snapshot(code, name):
    return {
        "ok": True,
        "fund_code": code,
        "fund_name": name,
        "latest_nav": 1.2,
        "daily_change": 0.5,
        "return_7d": 1.1,
        "return_30d": 2.2,
        "return_90d": 3.3,
        "return_1y": 4.4,
        "update_time": "2026-06-22",
        "data_source": "test",
        "is_real_data": True,
        "missing_fields": [],
    }


def test_memory_does_not_prefill_empty_pool_form(tmp_path):
    app = AppTest.from_file("app.py")
    _use_temp_storage(app, tmp_path)
    app.session_state["fund_pool_schema_version"] = 3
    app.session_state["fund_pool"] = []
    app.session_state["selected_code"] = None
    app.session_state["form_version"] = 0
    app.session_state["user_memory"] = {
        "last_selected_funds": [
            {
                "fund_name": "记忆基金",
                "fund_code": "123456",
                "theme": "AI",
                "updated_at": "2026-06-17 10:00",
            }
        ],
        "last_inputs": {
            "fund_name": "记忆基金",
            "fund_code": "123456",
            "position": "400",
            "metrics": {"nav": 1.23, "daily_return": 0.3},
        },
    }

    app.run(timeout=25)

    assert len(app.exception) == 0
    values = {text_input.label: text_input.value for text_input in app.text_input}
    assert values["基金名称"] == ""
    assert values["基金代码"] == ""
    assert values["当前净值（基金单位净值）"] == ""
    assert values["今日涨跌幅 (%)"] == ""
    assert values["我的持仓金额（元）"] == ""
    page_text = "\n".join(markdown.value for markdown in app.markdown)
    assert "记忆基金列表" not in page_text
    assert "记忆基金</b> <span class=\"badge\">记忆数据</span>" not in page_text


def test_logged_out_user_sees_login_gate(tmp_path):
    app = AppTest.from_file("app.py")
    app.session_state["auth_session_path_override"] = str(tmp_path / "user_session.json")

    app.run(timeout=25)

    assert len(app.exception) == 0
    page_text = "\n".join(markdown.value for markdown in app.markdown)
    assert "本地用户登录" in page_text
    assert "核心工作区" not in page_text


def test_real_auth_mode_shows_login_and_register_ui(monkeypatch, tmp_path):
    monkeypatch.setenv("FUNDPILOT_AUTH_MODE", "real")
    app = AppTest.from_file("app.py")
    app.session_state["auth_session_path_override"] = str(tmp_path / "user_session.json")

    app.run(timeout=25)

    labels = [text_input.label for text_input in app.text_input]
    page_text = "\n".join(markdown.value for markdown in app.markdown)
    assert "当前认证模式：real" in page_text
    assert "用户名或邮箱" in labels
    assert "注册用户名" in labels
    assert "邮箱" in labels
    assert "设置密码" in labels
    assert "确认密码" in labels


def test_feature_overview_stays_above_core_workspace(tmp_path):
    app = AppTest.from_file("app.py")
    _use_temp_storage(app, tmp_path)
    app.session_state["fund_pool_schema_version"] = 3
    app.session_state["fund_pool"] = []
    app.session_state["selected_code"] = None

    app.run(timeout=25)

    page_text = "\n".join(markdown.value for markdown in app.markdown)
    assert page_text.index("### 功能总览") < page_text.index("### 核心工作区")


def test_confirm_import_adds_to_queue_and_keeps_analysis_visible(tmp_path):
    app = AppTest.from_file("app.py")
    _use_temp_storage(app, tmp_path)
    app.session_state["fund_pool_schema_version"] = 3
    app.session_state["fund_pool"] = []
    app.session_state["selected_code"] = None
    app.session_state["form_version"] = 0
    app.session_state["user_memory"] = {
        "last_selected_funds": [],
        "last_inputs": {"fund_name": "", "fund_code": "", "position": "", "metrics": {}},
    }

    app.run(timeout=25)

    app.text_input(key="confirm_new_0_name").set_value("用户基金")
    app.text_input(key="confirm_new_0_code").set_value("123456")
    app.text_input(key="confirm_new_0_nav").set_value("1.2")
    app.text_input(key="confirm_new_0_daily_return").set_value("0.5")
    app.text_input(key="confirm_new_0_return_1m").set_value("2.0")
    app.text_input(key="confirm_new_0_return_3m").set_value("3.0")
    app.text_input(key="confirm_new_0_return_1y").set_value("4.0")
    next(button for button in app.button if button.label == "确认导入").click()
    app.run(timeout=25)

    assert len(app.exception) == 0
    assert app.session_state["analysis_state"]["visible"] is True
    assert app.session_state["scroll_target"] == "analysis-result"
    assert app.session_state["pending_funds"][0]["name"] == "用户基金"
    assert app.session_state["pending_funds"][0]["code"] == "123456"
    assert any("确认导入成功" in success.value for success in app.success)
    values = {text_input.label: text_input.value for text_input in app.text_input}
    assert values["基金名称"] == ""
    assert values["基金代码"] == ""


def test_market_code_change_clears_private_holding_fields(monkeypatch, tmp_path):
    from fund_trend.form_state import clear_private_form_fields_for_code_change

    state = {
        "last_market_prefill_code": "021580",
        "confirm_new_0_holding_amount": "10000",
        "confirm_new_0_holding_profit": "320",
        "confirm_new_0_holding_return": "3.2",
        "confirm_new_0_daily_return": "1.2",
    }

    changed = clear_private_form_fields_for_code_change(state, "confirm_new_0", "006502")

    assert changed is True
    assert "confirm_new_0_holding_amount" not in state
    assert "confirm_new_0_holding_profit" not in state
    assert "confirm_new_0_holding_return" not in state
    assert "confirm_new_0_daily_return" not in state


def test_public_market_prefill_never_contains_private_fields(monkeypatch):
    from fund_trend.form_state import public_market_prefill

    snapshot = _ok_market_snapshot("006502", "财通多策略")
    snapshot.update({"holding_amount": 999, "holding_profit": 88, "holding_return": 9})

    prefill = public_market_prefill(snapshot, {"name": snapshot["fund_name"], "code": snapshot["fund_code"]})

    assert prefill["code"] == "006502"
    assert prefill["name"] == "财通多策略"
    assert "holding_amount" not in prefill
    assert "holding_profit" not in prefill
    assert "holding_return" not in prefill


def test_commit_pending_queue_updates_fund_pool_without_overwrite(tmp_path):
    app = AppTest.from_file("app.py")
    _use_temp_storage(app, tmp_path)
    app.session_state["fund_pool_schema_version"] = 3
    app.session_state["fund_pool"] = []
    app.session_state["selected_code"] = None
    app.session_state["pending_funds"] = [
        {"name": "基金1", "code": "111111", "nav": 1.0, "confirmed": True},
        {"name": "基金2", "code": "222222", "nav": 2.0, "confirmed": True},
        {"name": "基金3", "code": "333333", "nav": 3.0, "confirmed": True},
    ]

    app.run(timeout=25)
    next(button for button in app.button if button.label == "提交全部").click()
    app.run(timeout=25)

    assert len(app.exception) == 0
    assert [fund["code"] for fund in app.session_state["fund_pool"]] == ["111111", "222222", "333333"]
    assert app.session_state["pending_funds"] == []


def test_duplicate_pending_confirm_warns_without_empty_code_error(tmp_path):
    app = AppTest.from_file("app.py")
    _use_temp_storage(app, tmp_path)
    app.session_state["fund_pool_schema_version"] = 3
    app.session_state["fund_pool"] = []
    app.session_state["selected_code"] = None
    app.session_state["pending_funds"] = [{"name": "已在队列", "code": "123456", "confirmed": True}]

    app.run(timeout=25)
    app.text_input(key="confirm_new_0_name").set_value("重复基金")
    app.text_input(key="confirm_new_0_code").set_value("123456")
    next(button for button in app.button if button.label == "确认导入").click()
    app.run(timeout=25)

    warnings = "\n".join(warning.value for warning in app.warning)
    assert "该基金已存在于队列中" in warnings
    assert "基金代码不能为空" not in warnings


def test_empty_code_confirm_uses_friendly_warning(tmp_path):
    app = AppTest.from_file("app.py")
    _use_temp_storage(app, tmp_path)
    app.session_state["fund_pool_schema_version"] = 3
    app.session_state["fund_pool"] = []
    app.session_state["selected_code"] = None

    app.run(timeout=25)
    app.text_input(key="confirm_new_0_name").set_value("缺代码基金")
    next(button for button in app.button if button.label == "确认导入").click()
    app.run(timeout=25)

    warnings = "\n".join(warning.value for warning in app.warning)
    assert "请填写基金代码或从OCR选择" in warnings
    assert "基金代码不能为空" not in warnings


def test_clear_form_button_is_one_way_and_does_not_restore_previous_values(tmp_path):
    app = AppTest.from_file("app.py")
    _use_temp_storage(app, tmp_path)
    app.session_state["fund_pool_schema_version"] = 3
    app.session_state["fund_pool"] = [
        {
            "name": "已有基金",
            "code": "111111",
            "nav": 1.5,
            "daily_return": 0.2,
        }
    ]
    app.session_state["selected_code"] = "111111"
    app.session_state["form_version"] = 0

    app.run(timeout=25)

    values = {text_input.label: text_input.value for text_input in app.text_input}
    assert values["基金名称"] == "已有基金"
    assert values["基金代码"] == "111111"

    next(button for button in app.button if button.label == "一键清空当前表单").click()
    app.run(timeout=25)
    next(button for button in app.button if button.label == "一键清空当前表单").click()
    app.run(timeout=25)

    values = {text_input.label: text_input.value for text_input in app.text_input}
    assert app.session_state["confirm_form_blank_mode"] is True
    assert values["基金名称"] == ""
    assert values["基金代码"] == ""
    assert values["当前净值（基金单位净值）"] == ""


def test_app_loads_persisted_fund_pool_on_refresh(tmp_path):
    path = tmp_path / "fund_pool.json"
    save_fund_pool([{"name": "持久化基金", "code": "654321", "holding_amount": 300}], path)
    app = AppTest.from_file("app.py")
    app.session_state["fund_pool_path_override"] = str(path)
    app.session_state["user_memory_path_override"] = str(tmp_path / "user_memory.json")

    app.run(timeout=25)

    assert len(app.exception) == 0
    assert app.session_state["fund_pool"][0]["code"] == "654321"
    assert any("持久化基金" in markdown.value for markdown in app.markdown)


def test_confirmed_fund_fields_survive_refresh_and_tab_switch(tmp_path):
    path = tmp_path / "fund_pool.json"
    save_fund_pool(
        [
            {
                "name": "确认基金",
                "code": "654321",
                "holding_amount": 400,
                "holding_profit": 5.79,
                "holding_return": 0.32,
                "nav": 1.2345,
                "daily_return": 0.2,
                "return_1m": 1.1,
                "return_3m": 2.2,
                "return_1y": 3.3,
                "confirmed": True,
            }
        ],
        path,
    )
    app = AppTest.from_file("app.py")
    app.session_state["fund_pool_path_override"] = str(path)
    app.session_state["user_memory_path_override"] = str(tmp_path / "user_memory.json")

    app.run(timeout=25)
    app.radio(key="primary_nav").set_value("组合诊断")
    app.run(timeout=25)
    app.radio(key="primary_nav").set_value("总览")
    app.run(timeout=25)

    fund = app.session_state["fund_pool"][0]
    page_text = "\n".join(markdown.value for markdown in app.markdown)
    assert fund["confirmed"] is True
    assert fund["holding_amount"] == 400
    assert fund["nav"] == 1.2345
    assert "确认基金" in page_text
    assert "400.00 元" in page_text


def test_empty_fund_pool_renders_without_crashing(tmp_path):
    app = AppTest.from_file("app.py")
    _use_temp_storage(app, tmp_path)
    app.session_state["fund_pool_schema_version"] = 3
    app.session_state["fund_pool"] = []
    app.session_state["selected_code"] = None
    app.session_state["form_version"] = 0
    app.session_state["edit_mode"] = True

    app.run(timeout=25)

    assert len(app.exception) == 0
    assert any("你还没有添加基金" in info.value for info in app.info)
    assert any(button.label == "载入示例基金池" for button in app.button)
    assert any(button.label == "确认导入" for button in app.button)


def test_first_render_starts_with_empty_fund_pool(tmp_path):
    app = AppTest.from_file("app.py")
    _use_temp_storage(app, tmp_path)
    app.session_state["fund_pool_schema_version"] = 3
    app.session_state["fund_pool"] = []
    app.session_state["selected_code"] = None

    app.run(timeout=25)

    assert len(app.exception) == 0
    assert app.session_state["fund_pool"] == []
    assert any("你还没有添加基金" in info.value for info in app.info)


def test_v12_top_navigation_theme_switch_and_upload_limit_hint(tmp_path):
    app = AppTest.from_file("app.py")
    _use_temp_storage(app, tmp_path)
    app.session_state["fund_pool_schema_version"] = 3
    app.session_state["fund_pool"] = []
    app.session_state["selected_code"] = None

    app.run(timeout=25)

    assert len(app.exception) == 0
    radios = {radio.label: radio for radio in app.radio}
    assert radios["主功能入口"].options == ["总览", "投资画像", "组合诊断", "关注与推荐", "收益记录"]
    assert radios["显示模式"].options == ["浅色", "深色"]
    assert radios["预测风格 / 风险偏好"].options == ["保守", "平衡", "激进"]
    assert app.session_state["theme_mode"] == "light"
    assert len(app.file_uploader) == 1
    assert app.file_uploader[0].label == "上传蚂蚁基金/支付宝基金截图（<10MB）"
    assert "<10MB" in app.file_uploader[0].help


def test_v12_light_theme_tokens_and_no_broken_daily_label(tmp_path):
    app = AppTest.from_file("app.py")
    _use_temp_storage(app, tmp_path)
    app.session_state["fund_pool_schema_version"] = 3
    app.session_state["fund_pool"] = []
    app.session_state["selected_code"] = None

    app.run(timeout=25)

    css = "\n".join(markdown.value for markdown in app.markdown if "--dash-background" in markdown.value)
    labels = [text_input.label for text_input in app.text_input]
    page_text = "\n".join(markdown.value for markdown in app.markdown)
    assert "--dash-background: #f5f7fb" in css
    assert "--dash-card-background: #ffffff" in css
    assert "--dash-text-primary: #111827" in css
    assert "--dash-input-background: #ffffff" in css
    assert "今日涨跌幅 (%)" in labels
    assert "今日不" not in page_text


def test_no_guard_word_and_no_duplicate_memory_fund_list(tmp_path):
    app = AppTest.from_file("app.py")
    _use_temp_storage(app, tmp_path)
    app.session_state["fund_pool_schema_version"] = 3
    app.session_state["fund_pool"] = [{"name": "唯一基金", "code": "111111", "holding_amount": 100}]
    app.session_state["selected_code"] = "111111"
    app.session_state["user_memory"] = {
        "last_selected_funds": [{"fund_name": "记忆基金", "fund_code": "222222"}],
        "last_inputs": {"fund_name": "记忆基金", "fund_code": "222222", "position": "200", "metrics": {}},
    }

    app.run(timeout=25)

    page_text = "\n".join(markdown.value for markdown in app.markdown)
    assert "守卫" not in page_text
    assert "记忆基金列表" not in page_text
    assert page_text.count("唯一基金") >= 1
    assert "记忆数据" not in page_text


def test_load_example_pool_button_loads_defaults_only_after_confirmation(tmp_path):
    app = AppTest.from_file("app.py")
    _use_temp_storage(app, tmp_path)
    app.run(timeout=25)

    app.checkbox(key="confirm_reset_all").check()
    next(button for button in app.button if button.label == "载入示例基金池").click()
    app.run(timeout=25)

    assert len(app.exception) == 0
    assert [fund["code"] for fund in app.session_state["fund_pool"]] == ["021580", "006502", "015790"]
    assert all(fund.get("is_example") for fund in app.session_state["fund_pool"])
