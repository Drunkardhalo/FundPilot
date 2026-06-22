from __future__ import annotations

from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from core.api.app import app
from core.api.client import FundPilotAPIClient
from core.services.forecast_service import ForecastService
from core.services.tracking_service import TrackingService


class FailingTrackingProvider:
    data_source = "failing"

    def get_tracking_index_snapshot(self, index_code=None, index_name=None, theme=None):
        raise RuntimeError("boom")


class StaticTrackingProvider:
    data_source = "static"

    def __init__(self, changes: dict[str, float] | None = None):
        self.changes = changes or {
            "CS人工智": -0.51,
            "半导体 / 集成电路相关指数": 1.2,
            "纳斯达克100": 0.35,
        }

    def get_tracking_index_snapshot(self, index_code=None, index_name=None, theme=None):
        if index_name not in self.changes:
            return {
                "ok": False,
                "index_name": index_name,
                "change_pct": None,
                "data_source": self.data_source,
                "is_real_data": False,
                "message": "暂无实时数据",
            }
        return {
            "ok": True,
            "index_name": index_name,
            "index_code": index_code,
            "latest": 1234.56,
            "change_pct": self.changes[index_name],
            "update_time": "2026-06-22 13:34",
            "data_source": self.data_source,
            "is_real_data": True,
        }


def test_tracking_service_resolves_required_manual_mappings():
    service = TrackingService(provider=FailingTrackingProvider())

    ai = service.resolve_tracking_index("021580", "华夏人工智能ETF联接D")
    nasdaq = service.resolve_tracking_index("270042", "广发纳斯达克100ETF联接(QDII)A")
    chip = service.resolve_tracking_index("006502", "财通集成电路产业股票A")

    assert ai["tracking_index_name"] == "CS人工智"
    assert ai["tracking_index_code"] is None
    assert ai["data_source"] == "manual_mapping"
    assert ai["confidence"] == "medium"
    assert nasdaq["tracking_index_name"] == "纳斯达克100"
    assert chip["tracking_index_name"] == "半导体 / 集成电路相关指数"


def test_tracking_service_unknown_mapping_returns_empty_index():
    data = TrackingService(provider=FailingTrackingProvider()).resolve_tracking_index("999999", "未知基金")

    assert data["ok"] is False
    assert data["tracking_index_name"] == "暂无跟踪指数"
    assert data["confidence"] == "none"


def test_tracking_provider_failure_does_not_crash_or_fake_realtime_data():
    data = TrackingService(provider=FailingTrackingProvider()).get_tracking_snapshot("021580", "华夏人工智能ETF联接D")

    assert data["ok"] is True
    assert data["tracking_index_name"] == "CS人工智"
    assert data["change_pct"] is None
    assert data["is_real_data"] is False
    assert data["message"] in {"跟踪指数实时数据获取失败", "暂无实时数据"}


def test_tracking_api_response_structure(monkeypatch, tmp_path):
    monkeypatch.setenv("FUNDPILOT_DB_PATH", str(tmp_path / "fundpilot.db"))
    client = TestClient(app)

    response = client.get("/api/market/tracking/021580", params={"fund_name": "华夏人工智能ETF联接D"})

    assert response.status_code == 200
    data = response.json()
    assert data["fund_code"] == "021580"
    assert data["tracking_index_name"] == "CS人工智"
    assert "change_pct" in data
    assert "is_real_data" in data
    assert "confidence" in data


def test_tracking_portfolio_estimation_excludes_missing_live_data():
    service = TrackingService(provider=StaticTrackingProvider({"CS人工智": 1.0}))
    funds = [
        {"code": "021580", "name": "华夏人工智能ETF联接D", "holding_amount": 1000},
        {"code": "006502", "name": "财通集成电路产业股票A", "holding_amount": 2000},
    ]

    data = service.build_portfolio_tracking(funds)

    assert data["portfolio_estimated_change_pct"] == 1.0
    assert data["portfolio_estimated_profit"] == 10.0
    assert len(data["included_items"]) == 1
    assert data["included_items"][0]["fund_code"] == "021580"
    assert len(data["missing_items"]) == 1
    assert data["missing_items"][0]["fund_code"] == "006502"


def test_api_client_tracking_methods_exist_and_call_expected_paths(monkeypatch):
    calls = []

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            if calls[-1]["url"].endswith("/api/market/tracking/portfolio"):
                return {"ok": True, "portfolio_estimated_change_pct": 0.27, "portfolio_estimated_profit": 9.6, "snapshots": []}
            return {
                "ok": True,
                "fund_code": "021580",
                "fund_name": "华夏人工智能ETF联接D",
                "tracking_index_name": "CS人工智",
                "change_pct": -0.51,
                "update_time": "2026-06-22 13:34",
                "data_source": "eastmoney",
                "is_real_data": True,
                "confidence": "high",
            }

    def fake_request(method, url, **kwargs):
        calls.append({"method": method, "url": url, "kwargs": kwargs})
        return FakeResponse()

    monkeypatch.setattr("core.api.client.requests.request", fake_request)
    client = FundPilotAPIClient(base_url="http://api.test", local_fallback=False)

    tracking = client.market_tracking("021580", "华夏人工智能ETF联接D")
    portfolio = client.market_tracking_portfolio(user_id=1)

    assert hasattr(client, "market_tracking")
    assert hasattr(client, "market_tracking_portfolio")
    assert tracking["tracking_index_name"] == "CS人工智"
    assert portfolio["portfolio_estimated_profit"] == 9.6
    assert calls[0]["url"] == "http://api.test/api/market/tracking/021580"
    assert calls[0]["kwargs"]["params"] == {"fund_name": "华夏人工智能ETF联接D"}
    assert calls[1]["url"] == "http://api.test/api/market/tracking/portfolio"
    assert calls[1]["kwargs"]["params"] == {"user_id": 1}


def test_tracking_change_influences_forecast_reasoning():
    fund = {
        "name": "测试基金",
        "code": "021580",
        "nav": 1.2,
        "daily_return": 0.5,
        "return_7d": 1.0,
        "return_30d": 2.0,
        "return_90d": 3.0,
        "return_1y": 4.0,
        "latest_high": 1.3,
        "previous_high": 1.1,
        "latest_low": 1.0,
        "previous_low": 0.95,
        "theme_heat": 70,
    }
    with_tracking = dict(fund, tracking_index_change_pct=2.2)

    base = ForecastService().forecast_tplus(fund, mode="balanced")
    boosted = ForecastService().forecast_tplus(with_tracking, mode="balanced")

    assert boosted["next_1d_up_probability"] >= base["next_1d_up_probability"]
    assert "盘中指数波动仅作参考" in boosted["reason_summary"]


def test_app_renders_tracking_fields_without_altering_fund_pool(tmp_path):
    app_test = AppTest.from_file("app.py")
    app_test.session_state["fund_pool_path_override"] = str(tmp_path / "fund_pool.json")
    app_test.session_state["user_memory_path_override"] = str(tmp_path / "user_memory.json")
    app_test.session_state["fund_pool_schema_version"] = 3
    app_test.session_state["fund_pool"] = [
        {"name": "华夏人工智能ETF联接D", "code": "021580", "holding_amount": 1000, "confirmed": True}
    ]
    app_test.session_state["selected_code"] = "021580"
    app_test.session_state["tracking_snapshots_by_code"] = {
        "021580": {
            "fund_code": "021580",
            "tracking_index_name": "CS人工智",
            "change_pct": -0.51,
            "update_time": "2026-06-22 13:34",
            "data_source": "eastmoney",
            "is_real_data": True,
        }
    }
    original_pool = [dict(item) for item in app_test.session_state["fund_pool"]]

    app_test.run(timeout=25)

    assert len(app_test.exception) == 0
    page_text = "\n".join(markdown.value for markdown in app_test.markdown)
    assert "市场脉搏" in page_text
    assert "跟踪指数：CS人工智" in page_text
    assert "实时涨跌" in page_text
    assert app_test.session_state["fund_pool"] == original_pool
