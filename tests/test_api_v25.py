from __future__ import annotations

from fastapi.testclient import TestClient

from core.api.app import app


def _client(monkeypatch, tmp_path) -> TestClient:
    monkeypatch.setenv("FUNDPILOT_DB_PATH", str(tmp_path / "fundpilot.db"))
    return TestClient(app)


def _login(client: TestClient) -> dict:
    response = client.post("/api/auth/login", json={"username": "API 用户"})
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["user_id"]
    assert data["token"]
    return data


def _fund_payload() -> dict:
    return {
        "name": "华夏人工智能ETF联接D",
        "code": "021580",
        "theme": "AI",
        "nav": 1.2345,
        "daily_return": 0.5,
        "return_1m": 5.0,
        "return_3m": 8.0,
        "return_1y": 12.0,
        "holding_amount": 1000,
        "holding_profit": 32,
        "holding_return": 3.2,
        "latest_high": 1.3,
        "latest_low": 1.1,
        "theme_heat": 80,
        "confirmed": True,
    }


def test_api_fund_add_get_update_delete(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    auth = _login(client)
    user_id = auth["user_id"]
    fund = _fund_payload()

    added = client.post("/api/funds/add", json={"user_id": user_id, "fund": fund})
    assert added.status_code == 200
    assert added.json()["fund"]["code"] == "021580"

    listed = client.get("/api/funds", params={"user_id": user_id})
    assert listed.status_code == 200
    assert [item["code"] for item in listed.json()["funds"]] == ["021580"]

    fetched = client.get("/api/funds/021580", params={"user_id": user_id})
    assert fetched.status_code == 200
    assert fetched.json()["fund"]["name"] == "华夏人工智能ETF联接D"

    fund["nav"] = 1.25
    updated = client.post("/api/funds/update", json={"user_id": user_id, "fund": fund})
    assert updated.status_code == 200
    assert updated.json()["fund"]["nav"] == 1.25

    deleted = client.post("/api/funds/delete", json={"user_id": user_id, "fund_code": "021580"})
    assert deleted.status_code == 200
    assert client.get("/api/funds", params={"user_id": user_id}).json()["funds"] == []


def test_api_login_logout_and_profile(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    auth = _login(client)

    profile = client.get("/api/user/profile", params={"token": auth["token"]})
    assert profile.status_code == 200
    assert profile.json()["profile"]["username"]

    logout = client.post("/api/auth/logout", json={"token": auth["token"]})
    assert logout.status_code == 200
    assert client.get("/api/user/profile", params={"token": auth["token"]}).json()["ok"] is False


def test_api_register_real_user_uses_hash_and_can_login(monkeypatch, tmp_path):
    monkeypatch.setenv("FUNDPILOT_DB_PATH", str(tmp_path / "fundpilot.db"))
    client = TestClient(app)

    registered = client.post(
        "/api/auth/register",
        json={
            "username": "alice",
            "email": "alice@example.com",
            "password": "secret123",
            "confirm_password": "secret123",
        },
    ).json()

    assert registered["ok"] is True
    assert "password_hash" not in registered

    login = client.post("/api/auth/login", json={"username": "alice@example.com", "password": "secret123"}).json()
    assert login["ok"] is True
    assert login["user_id"] == registered["user_id"]

    bad = client.post("/api/auth/login", json={"username": "alice@example.com", "password": "wrong"}).json()
    assert bad["ok"] is False


def test_api_analysis_risk_trend_and_mode(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    fund = _fund_payload()

    risk = client.post("/api/analyze/risk", json={"fund": fund})
    assert risk.status_code == 200
    risk_data = risk.json()
    assert risk_data["ok"] is True
    assert 0 <= risk_data["analysis"]["risk_score"] <= 100
    assert {"level", "color", "class_name", "action"} <= set(risk_data["risk"])

    trend = client.post("/api/analyze/trend", json={"fund": fund})
    assert trend.status_code == 200
    trend_data = trend.json()["analysis"]
    assert trend_data["status"] == "ok"
    assert "one_week_scripts" in trend_data
    assert "short_term_view" in trend_data

    mode = client.post("/api/analyze/mode", json={"fund": fund, "mode": "aggressive"})
    assert mode.status_code == 200
    prediction = mode.json()["prediction"]
    assert prediction["mode"] == "激进"
    assert {"up_probability", "sideways_probability", "down_probability", "action_bias"} <= set(prediction)
    forbidden = "必须买 保证收益 稳赚 重仓买入"
    assert not any(word in prediction["action_bias"] for word in forbidden.split())


def test_api_mock_market_and_llm_interfaces(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)

    market = client.get("/api/market/fund/021580")
    assert market.status_code == 200
    assert "data_source" in market.json()
    assert "is_real_data" in market.json()
    assert "missing_fields" in market.json()

    llm = client.post("/api/llm/explain", json={"fund": _fund_payload(), "risk_score": 62, "mode": "balanced"})
    assert llm.status_code == 200
    assert "provider" in llm.json()
    assert "不构成投资建议" in llm.json()["suggestion"]


def test_api_user_data_endpoints(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    user_id = _login(client)["user_id"]

    watch = client.post(
        "/api/funds/watchlist/add",
        json={"user_id": user_id, "item": {"fund_name": "红利方向", "fund_code": "DIR001", "category": "红利"}},
    )
    assert watch.status_code == 200
    assert client.get("/api/funds/watchlist", params={"user_id": user_id}).json()["watchlist"][0]["fund_code"] == "DIR001"

    daily = client.post(
        "/api/funds/daily-returns/add",
        json={"user_id": user_id, "record": {"date": "2026-06-22", "daily_profit": 12.5}},
    )
    assert daily.status_code == 200
    assert client.get("/api/funds/daily-returns", params={"user_id": user_id}).json()["daily_returns"][0]["daily_profit"] == 12.5

    memory = client.post(
        "/api/funds/memory",
        json={"user_id": user_id, "memory": {"last_selected_funds": [], "last_inputs": {"fund_name": "测试基金"}}},
    )
    assert memory.status_code == 200
    assert client.get("/api/funds/memory", params={"user_id": user_id}).json()["memory"]["last_inputs"]["fund_name"] == "测试基金"

    profile = client.post(
        "/api/funds/profile",
        json={"user_id": user_id, "profile": {"risk_preference": "稳健", "max_drawdown": "5%", "horizon": "长线：1年以上"}},
    )
    assert profile.status_code == 200
    assert client.get("/api/funds/profile", params={"user_id": user_id}).json()["profile"]["risk_preference"] == "稳健"
