from core.integrations.llm_client import DisabledLLMClient
from core.integrations.market_provider import DisabledMarketProvider
from core.services.analytics_service import AnalyticsService
from core.services.fund_service import FundService
from core.services.mode_engine import normalize_mode
from core.services.risk_engine import risk_band
from core.services.user_service import UserService, verify_password
from core.state.state_manager import StateManager
from core.storage.db import Database, default_database


def test_sqlite_schema_and_user_bound_fund_flow(tmp_path):
    db = Database(tmp_path / "fundpilot.db")
    user_service = UserService(db)
    fund_service = FundService(db)

    auth = user_service.login("Beta 用户")
    user_id = auth["user_id"]

    fund_service.save_fund_pool(
        user_id,
        [{"name": "测试基金", "code": "123456", "nav": 1.2, "confirmed": True}],
    )
    fund_service.save_watchlist(
        user_id,
        [{"fund_name": "关注方向", "fund_code": "DIR001", "category": "宽基"}],
    )
    fund_service.save_daily_returns(
        user_id,
        [{"date": "2026-06-18", "daily_profit": 5, "daily_profit_rate": 0.2}],
    )
    fund_service.save_user_memory(user_id, {"last_selected_funds": [], "last_inputs": {"fund_name": "测试基金"}})

    assert fund_service.load_fund_pool(user_id)[0]["code"] == "123456"
    assert fund_service.load_watchlist(user_id)[0]["fund_code"] == "DIR001"
    assert fund_service.load_daily_returns(user_id)[0]["date"] == "2026-06-18"
    assert fund_service.load_user_memory(user_id)["last_inputs"]["fund_name"] == "测试基金"


def test_user_id_data_isolation(tmp_path):
    db = Database(tmp_path / "fundpilot.db")
    user_service = UserService(db)
    fund_service = FundService(db)
    user_a = user_service.login("alice")["user_id"]
    user_b = user_service.login("bob")["user_id"]

    fund_service.save_fund_pool(user_a, [{"name": "A基金", "code": "111111", "confirmed": True}])
    fund_service.save_fund_pool(user_b, [{"name": "B基金", "code": "222222", "confirmed": True}])
    fund_service.save_watchlist(user_a, [{"fund_name": "A关注", "fund_code": "A001"}])
    fund_service.save_daily_returns(user_b, [{"date": "2026-06-22", "daily_profit": 8}])

    assert [fund["code"] for fund in fund_service.load_fund_pool(user_a)] == ["111111"]
    assert [fund["code"] for fund in fund_service.load_fund_pool(user_b)] == ["222222"]
    assert fund_service.load_watchlist(user_b) == []
    assert fund_service.load_daily_returns(user_a) == []


def test_user_session_restore_and_logout(tmp_path):
    db = Database(tmp_path / "fundpilot.db")
    service = UserService(db)
    auth = service.login("drunk")

    restored = service.restore_session(auth["session_token"])
    assert restored["username"] == "drunk"

    service.logout(auth["session_token"])
    assert service.restore_session(auth["session_token"]) is None


def test_state_manager_submit_lock_payload_and_reset():
    state = {"confirm_x_code": "123456"}
    manager = StateManager(state)

    assert manager.acquire_submit_lock() is True
    assert manager.acquire_submit_lock() is False
    payload = manager.snapshot_payload({"code": "123456"})
    assert manager.validate_submit_payload(payload) == (True, "")

    manager.push_undo("fund_pool", [{"code": "123456"}])
    assert manager.pop_undo()["key"] == "fund_pool"

    manager.reset_after_submit()
    assert state["submit_lock"] is False
    assert state["form_state"] == {}
    assert "confirm_x_code" not in state


def test_state_manager_empty_code_uses_friendly_message():
    manager = StateManager({})
    ok, message = manager.validate_submit_payload({"code": ""})
    assert ok is False
    assert "请填写基金代码或从OCR选择" in message


def test_risk_engine_thresholds():
    assert risk_band(81)["class_name"] == "risk-high"
    assert "减仓/清仓" in risk_band(81)["action"]
    assert risk_band(50)["class_name"] == "risk-mid"
    assert risk_band(49)["class_name"] == "risk-low"


def test_mode_engine_accepts_english_modes():
    assert normalize_mode("conservative") == "保守"
    assert normalize_mode("balanced") == "平衡"
    assert normalize_mode("aggressive") == "激进"


def test_real_user_registration_hashes_password_and_login_toast_payload(tmp_path):
    service = UserService(default_database(tmp_path / "fundpilot.db"))

    auth = service.register("alice", "alice@example.com", "secret123", "secret123")
    user = service.users.get_user_by_username("alice")

    assert auth["username"] == "alice"
    assert auth["session_token"]
    assert user["password_hash"] != "secret123"
    assert verify_password("secret123", user["password_hash"]) is True

    login = service.login_with_password("alice@example.com", "secret123")
    assert login["user_id"] == auth["user_id"]
    assert login["display_name"] == "alice"


def test_analytics_service_runs_existing_engine():
    service = AnalyticsService()
    fund = {
        "name": "测试基金",
        "code": "123456",
        "nav": 1.2,
        "daily_return": 0.5,
        "return_1m": 2.0,
        "return_3m": 3.0,
        "return_1y": 4.0,
    }
    analysis = service.analyze(fund)
    assert analysis is not None
    assert 0 <= analysis.risk_score <= 100
    assert service.prediction_view(analysis, fund, mode="aggressive").mode == "激进"


def test_disabled_interfaces_are_reserved_only():
    llm_response = DisabledLLMClient().explain({"prompt": "hello"})
    assert llm_response["enabled"] is False
    assert "LLM 当前未启用" in llm_response["explanation"]

    try:
        DisabledMarketProvider().get_fund_snapshot("123456")
    except RuntimeError as exc:
        assert "disabled" in str(exc).lower()
    else:  # pragma: no cover
        raise AssertionError("Disabled market provider should fail")
