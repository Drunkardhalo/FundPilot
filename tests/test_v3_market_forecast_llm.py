from __future__ import annotations

from fastapi.testclient import TestClient

from core.api.app import app
from core.api.client import FundPilotAPIClient
from core.integrations.llm_client import DisabledLLMClient, MockLLMClient
from core.integrations.market_provider import CompositeMarketProvider, EastmoneyProvider, MarketDataError
from core.services.analytics_service import AnalyticsService
from core.services.forecast_service import ForecastService


class FailingProvider:
    data_source = "failing"

    def get_fund_snapshot(self, fund_code: str):
        raise MarketDataError("boom")


class SuccessProvider:
    data_source = "success"

    def get_fund_snapshot(self, fund_code: str):
        return {
            "ok": True,
            "fund_code": fund_code,
            "fund_name": "测试基金",
            "latest_nav": 1.2,
            "daily_change": 0.5,
            "return_7d": 1.2,
            "return_30d": 3.4,
            "return_90d": 5.6,
            "return_1y": 8.9,
            "update_time": "2026-06-22",
            "data_source": "success",
            "is_real_data": True,
            "missing_fields": [],
        }


def _fund(high_risk: bool = False) -> dict:
    return {
        "name": "测试基金",
        "code": "006502",
        "nav": 1.2,
        "latest_nav": 1.2,
        "daily_return": 1.1 if not high_risk else 5.5,
        "daily_change": 1.1 if not high_risk else 5.5,
        "return_7d": 2.0 if not high_risk else 10.0,
        "return_30d": 4.0 if not high_risk else 18.0,
        "return_90d": 6.0 if not high_risk else 28.0,
        "return_1y": 12.0,
        "latest_high": 1.25,
        "previous_high": 1.15,
        "latest_low": 1.05,
        "previous_low": 1.0,
        "ma_deviation": 2.0 if not high_risk else 13.0,
        "theme_heat": 70 if not high_risk else 88,
        "is_real_data": True,
        "data_source": "eastmoney",
    }


def test_market_provider_fallback_mock_is_marked_not_real():
    provider = CompositeMarketProvider([FailingProvider()], allow_mock=True)
    data = provider.get_fund_snapshot("006502")

    assert data["ok"] is True
    assert data["data_source"] == "mock"
    assert data["is_real_data"] is False
    assert "获取失败" in data["message"]


def test_market_provider_success_structure_is_complete():
    provider = CompositeMarketProvider([SuccessProvider()], allow_mock=True)
    data = provider.get_fund_snapshot("006502")

    assert data["ok"] is True
    assert data["fund_code"] == "006502"
    assert data["fund_name"] == "测试基金"
    assert data["is_real_data"] is True
    assert {"latest_nav", "daily_change", "return_30d", "return_90d", "return_1y"} <= set(data)


def test_market_provider_failure_can_return_ok_false_when_mock_disabled():
    provider = CompositeMarketProvider([FailingProvider()], allow_mock=False)
    data = provider.get_fund_snapshot("006502")

    assert data["ok"] is False
    assert data["data_source"] == "none"
    assert data["is_real_data"] is False


def test_market_api_standard_response(monkeypatch, tmp_path):
    monkeypatch.setenv("FUNDPILOT_DB_PATH", str(tmp_path / "fundpilot.db"))
    monkeypatch.setenv("FUNDPILOT_MARKET_ALLOW_MOCK", "true")
    client = TestClient(app)

    response = client.get("/api/market/fund/006502")
    assert response.status_code == 200
    data = response.json()
    assert "ok" in data
    assert data["fund_code"] == "006502"
    assert "is_real_data" in data
    assert "missing_fields" in data


def test_market_history_api_response_structure(monkeypatch, tmp_path):
    monkeypatch.setenv("FUNDPILOT_DB_PATH", str(tmp_path / "fundpilot.db"))
    monkeypatch.setenv("FUNDPILOT_MARKET_ALLOW_MOCK", "true")
    client = TestClient(app)

    response = client.get("/api/market/fund/021580/history", params={"days": 120})
    assert response.status_code == 200
    data = response.json()
    assert data["fund_code"] == "021580"
    assert data["days"] == 120
    assert "history" in data
    assert "is_real_data" in data
    assert "data_source" in data
    if not data["ok"]:
        assert data["history"] == []
        assert data["is_real_data"] is False


def test_market_api_failure_response_for_bad_code(monkeypatch, tmp_path):
    monkeypatch.setenv("FUNDPILOT_DB_PATH", str(tmp_path / "fundpilot.db"))
    client = TestClient(app)

    response = client.get("/api/market/fund/bad")
    assert response.status_code == 200
    assert response.json()["ok"] is False
    assert response.json()["is_real_data"] is False


def test_forecast_modes_differ_and_conservative_lowers_high_risk_upside():
    service = ForecastService()
    conservative = service.forecast_tplus(_fund(high_risk=True), mode="conservative")
    balanced = service.forecast_tplus(_fund(high_risk=True), mode="balanced")
    aggressive = service.forecast_tplus(_fund(high_risk=True), mode="aggressive")

    assert conservative["next_1d_up_probability"] < balanced["next_1d_up_probability"]
    assert aggressive["next_1d_up_probability"] >= conservative["next_1d_up_probability"]
    assert "高波动" in aggressive["reason_summary"]
    assert "不构成投资建议" in aggressive["disclaimer"]


def test_prediction_modes_have_distinct_cards_and_reasoning():
    service = AnalyticsService()
    fund = _fund(high_risk=True) | {"created_new_high": True, "acceleration": 4.2}
    analysis = service.analyze(fund)

    conservative = service.prediction_view(analysis, fund, mode="conservative")
    balanced = service.prediction_view(analysis, fund, mode="balanced")
    aggressive = service.prediction_view(analysis, fund, mode="aggressive")

    assert conservative.action_bias != aggressive.action_bias
    assert conservative.reason_summary != balanced.reason_summary != aggressive.reason_summary
    assert len(conservative.mode_cards) == 3
    probabilities = {(card["up_probability"], card["sideways_probability"], card["down_probability"]) for card in conservative.mode_cards}
    assert len(probabilities) > 1
    assert not any(word in aggressive.action_bias for word in ("保证上涨", "稳赚", "重仓买入"))


def test_consensus_note_only_when_all_mode_outputs_match():
    cards = [
        {"operation_tendency": "一致", "up_probability": 33, "sideways_probability": 34, "down_probability": 33},
        {"operation_tendency": "一致", "up_probability": 33, "sideways_probability": 34, "down_probability": 33},
        {"operation_tendency": "一致", "up_probability": 33, "sideways_probability": 34, "down_probability": 33},
    ]
    from fund_trend.prediction_modes import _consensus_note

    assert _consensus_note(cards) == "三种模式均指向相同结论，说明当前信号较一致。"


def test_history_rows_can_derive_trend_structure():
    history = [
        {"date": f"2026-05-{day:02d}", "nav": 1 + day * 0.01, "change_pct": 0.2}
        for day in range(1, 31)
    ]
    result = AnalyticsService().derive_trend_structure(history)

    assert result["ok"] is True
    fields = result["derived_fields"]
    assert fields["latest_high"] > fields["latest_low"]
    assert "ma_deviation" in fields
    assert "created_new_high" in fields


def test_insufficient_history_does_not_fabricate_structure():
    result = AnalyticsService().derive_trend_structure([{"date": "2026-06-01", "nav": 1.0}])

    assert result["ok"] is False
    assert result["derived_fields"] == {}
    assert "历史数据不足" in result["message"]


def test_eastmoney_history_parser(monkeypatch):
    payload = "var Data_netWorthTrend = [{x:1717200000000,y:1.01,equityReturn:0.1},{x:1717286400000,y:1.02,equityReturn:0.2}];"

    def fake_fetch(self, code):
        return payload

    monkeypatch.setattr(EastmoneyProvider, "_fetch_performance_text", fake_fetch)
    rows = EastmoneyProvider().get_fund_history("021580", days=120)

    assert [row["nav"] for row in rows] == [1.01, 1.02]
    assert [row["change_pct"] for row in rows] == [0.1, 0.2]
    assert all(row["date"].startswith("2024-") for row in rows)


def test_forecast_api_response_structure(monkeypatch, tmp_path):
    monkeypatch.setenv("FUNDPILOT_DB_PATH", str(tmp_path / "fundpilot.db"))
    client = TestClient(app)

    response = client.post("/api/forecast/tplus", json={"fund_code": "006502", "mode": "balanced", "fund": _fund()})
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert {"next_1d_up_probability", "next_2d_up_probability", "confidence", "reason_summary"} <= set(data)


def test_llm_default_disabled_and_safe_words():
    response = DisabledLLMClient().explain({"risk_score": 80, "mode": "balanced"})

    assert response["enabled"] is False
    assert "LLM 当前未启用" in response["explanation"]
    assert "不构成投资建议" in response["suggestion"]

    mock = MockLLMClient().explain({"risk_score": 80, "mode": "aggressive"})
    assert not any(word in (mock["explanation"] + mock["suggestion"]) for word in ("保证收益", "稳赚", "重仓买入"))


def test_llm_api_disabled_response(monkeypatch, tmp_path):
    monkeypatch.setenv("FUNDPILOT_DB_PATH", str(tmp_path / "fundpilot.db"))
    monkeypatch.delenv("FUNDPILOT_LLM_ENABLED", raising=False)
    client = TestClient(app)

    response = client.post("/api/llm/explain", json={"fund": _fund(), "risk_score": 60, "mode": "balanced"})
    assert response.status_code == 200
    data = response.json()
    assert data["enabled"] is False
    assert "规则解释" in data["explanation"]


def test_api_client_market_fallback_and_manual_values_not_overwritten(monkeypatch):
    client = FundPilotAPIClient(prefer_local=True)
    monkeypatch.setenv("FUNDPILOT_MARKET_ALLOW_MOCK", "true")
    data = client.market_fund("006502")

    assert data["fund_code"] == "006502"
    assert "is_real_data" in data

    existing = {"name": "手动基金", "nav": "1.00"}
    fetched = {"name": "真实基金", "nav": "1.20", "daily_return": "0.5"}
    merged = _merge_without_overwrite(existing, fetched, allow_overwrite=False)
    assert merged["name"] == "手动基金"
    assert merged["nav"] == "1.00"
    assert merged["daily_return"] == "0.5"


def test_api_client_market_method_calls_expected_path(monkeypatch):
    calls = []

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "ok": True,
                "fund_code": "021580",
                "fund_name": "华夏人工智能ETF联接D",
                "latest_nav": 1.234,
                "daily_change": 0.56,
                "data_source": "eastmoney",
                "is_real_data": True,
                "missing_fields": [],
            }

    def fake_request(method, url, **kwargs):
        calls.append({"method": method, "url": url, "kwargs": kwargs})
        return FakeResponse()

    monkeypatch.setattr("core.api.client.requests.request", fake_request)
    client = FundPilotAPIClient(base_url="http://api.test", local_fallback=False)

    data = client.market_fund("021580")

    assert hasattr(client, "market_fund")
    assert hasattr(client, "fetch_market_fund")
    assert data["fund_code"] == "021580"
    assert data["fund_name"] == "华夏人工智能ETF联接D"
    assert data["latest_nav"] == 1.234
    assert data["daily_change"] == 0.56
    assert data["is_real_data"] is True
    assert calls == [
        {
            "method": "GET",
            "url": "http://api.test/api/market/fund/021580",
            "kwargs": {"params": None, "json": None, "timeout": 2.5},
        }
    ]

    calls.clear()
    assert client.fetch_market_fund("021580")["fund_code"] == "021580"
    assert calls[0]["url"] == "http://api.test/api/market/fund/021580"


def test_api_client_market_history_method_calls_expected_path(monkeypatch):
    calls = []

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "ok": True,
                "fund_code": "021580",
                "days": 120,
                "history": [{"date": "2026-06-18", "nav": 1.234, "change_pct": 0.56}],
                "data_source": "eastmoney",
                "is_real_data": True,
            }

    def fake_request(method, url, **kwargs):
        calls.append({"method": method, "url": url, "kwargs": kwargs})
        return FakeResponse()

    monkeypatch.setattr("core.api.client.requests.request", fake_request)
    client = FundPilotAPIClient(base_url="http://api.test", local_fallback=False)

    data = client.market_fund_history("021580", days=120)

    assert data["history"][0]["nav"] == 1.234
    assert calls == [
        {
            "method": "GET",
            "url": "http://api.test/api/market/fund/021580/history",
            "kwargs": {"params": {"days": 120}, "json": None, "timeout": 2.5},
        }
    ]


def test_api_client_methods_used_by_app_exist():
    client = FundPilotAPIClient(prefer_local=True)

    for method_name in (
        "market_fund",
        "fetch_market_fund",
        "market_fund_history",
        "forecast_tplus",
        "llm_explain",
        "analyze_risk",
        "analyze_trend",
        "analyze_mode",
    ):
        assert callable(getattr(client, method_name))


def _merge_without_overwrite(existing: dict, fetched: dict, *, allow_overwrite: bool) -> dict:
    result = dict(existing)
    for key, value in fetched.items():
        if value in {None, ""}:
            continue
        if allow_overwrite or not result.get(key):
            result[key] = value
    return result
