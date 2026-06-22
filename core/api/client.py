from __future__ import annotations

import os
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

import requests


DEFAULT_API_URL = "http://127.0.0.1:8000"


class FundPilotAPIClient:
    """Small HTTP client used by Streamlit.

    In production it talks to FastAPI. During Streamlit component tests or
    one-process local runs it can fall back to the same service layer behind
    the API so the UI never imports repositories or SQLite directly.
    """

    def __init__(
        self,
        base_url: str | None = None,
        *,
        timeout: float = 2.5,
        local_fallback: bool = True,
        db_path: str | Path | None = None,
        legacy_paths: dict[str, Any] | None = None,
        prefer_local: bool = False,
    ):
        self.base_url = (base_url or os.getenv("FUNDPILOT_API_URL") or DEFAULT_API_URL).rstrip("/")
        self.timeout = timeout
        self.local_fallback = local_fallback
        self.db_path = Path(db_path) if db_path else None
        self.legacy_paths = legacy_paths or {}
        self.prefer_local = prefer_local

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/api/health", fallback=lambda: {"ok": True, "source": "local-fallback"})

    def login(self, username: str) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/auth/login",
            json={"username": username},
            fallback=lambda: _local_login(username, self.db_path),
        )

    def login_with_password(self, username: str, password: str) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/auth/login",
            json={"username": username, "password": password},
            fallback=lambda: _local_login_with_password(username, password, self.db_path),
        )

    def register(self, username: str, email: str, password: str, confirm_password: str) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/auth/register",
            json={"username": username, "email": email, "password": password, "confirm_password": confirm_password},
            fallback=lambda: _local_register(username, email, password, confirm_password, self.db_path),
        )

    def logout(self, token: str | None) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/auth/logout",
            json={"token": token},
            fallback=lambda: _local_logout(token, self.db_path),
        )

    def restore_profile(self, token: str | None) -> dict[str, Any]:
        return self._request(
            "GET",
            "/api/user/profile",
            params={"token": token},
            fallback=lambda: _local_restore_profile(token, self.db_path),
        )

    def list_funds(self, user_id: int) -> list[dict[str, Any]]:
        data = self._request(
            "GET",
            "/api/funds",
            params={"user_id": user_id},
            fallback=lambda: {"ok": True, "funds": self._legacy_or_funds(user_id)},
        )
        return data.get("funds", [])

    def replace_funds(self, user_id: int, funds: list[dict[str, Any]]) -> list[dict[str, Any]]:
        data = self._request(
            "POST",
            "/api/funds/replace",
            json={"user_id": user_id, "funds": funds},
            fallback=lambda: {"ok": True, "funds": self._save_legacy_or_funds(user_id, funds)},
        )
        return data.get("funds", [])

    def add_fund(self, user_id: int, fund: dict[str, Any]) -> dict[str, Any]:
        data = self._request(
            "POST",
            "/api/funds/add",
            json={"user_id": user_id, "fund": fund},
            fallback=lambda: {"ok": True, "fund": _local_fund_service(self.db_path).upsert_fund(user_id, fund)},
        )
        return data.get("fund", {})

    def update_fund(self, user_id: int, fund: dict[str, Any]) -> dict[str, Any]:
        data = self._request(
            "POST",
            "/api/funds/update",
            json={"user_id": user_id, "fund": fund},
            fallback=lambda: {"ok": True, "fund": _local_fund_service(self.db_path).upsert_fund(user_id, fund)},
        )
        return data.get("fund", {})

    def delete_fund(self, user_id: int, fund_code: str) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/funds/delete",
            json={"user_id": user_id, "fund_code": fund_code},
            fallback=lambda: _local_delete_fund(user_id, fund_code, self.db_path),
        )

    def list_watchlist(self, user_id: int) -> list[dict[str, Any]]:
        data = self._request(
            "GET",
            "/api/funds/watchlist",
            params={"user_id": user_id},
            fallback=lambda: {"ok": True, "watchlist": self._legacy_or_watchlist(user_id)},
        )
        return data.get("watchlist", [])

    def replace_watchlist(self, user_id: int, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        data = self._request(
            "POST",
            "/api/funds/watchlist/replace",
            json={"user_id": user_id, "items": items},
            fallback=lambda: {"ok": True, "watchlist": self._save_legacy_or_watchlist(user_id, items)},
        )
        return data.get("watchlist", [])

    def list_daily_returns(self, user_id: int) -> list[dict[str, Any]]:
        data = self._request(
            "GET",
            "/api/funds/daily-returns",
            params={"user_id": user_id},
            fallback=lambda: {"ok": True, "daily_returns": self._legacy_or_daily_returns(user_id)},
        )
        return data.get("daily_returns", [])

    def replace_daily_returns(self, user_id: int, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        data = self._request(
            "POST",
            "/api/funds/daily-returns/replace",
            json={"user_id": user_id, "records": records},
            fallback=lambda: {"ok": True, "daily_returns": self._save_legacy_or_daily_returns(user_id, records)},
        )
        return data.get("daily_returns", [])

    def load_user_memory(self, user_id: int) -> dict[str, Any]:
        data = self._request(
            "GET",
            "/api/funds/memory",
            params={"user_id": user_id},
            fallback=lambda: {"ok": True, "memory": self._legacy_or_user_memory(user_id)},
        )
        return data.get("memory", {})

    def save_user_memory(self, user_id: int, memory: dict[str, Any]) -> dict[str, Any]:
        data = self._request(
            "POST",
            "/api/funds/memory",
            json={"user_id": user_id, "memory": memory},
            fallback=lambda: {"ok": True, "memory": self._save_legacy_or_user_memory(user_id, memory)},
        )
        return data.get("memory", {})

    def load_profile(self, user_id: int) -> dict[str, Any]:
        data = self._request(
            "GET",
            "/api/funds/profile",
            params={"user_id": user_id},
            fallback=lambda: {"ok": True, "profile": self._legacy_or_profile(user_id)},
        )
        return data.get("profile", {})

    def save_profile(self, user_id: int, profile: dict[str, Any]) -> dict[str, Any]:
        data = self._request(
            "POST",
            "/api/funds/profile",
            json={"user_id": user_id, "profile": profile},
            fallback=lambda: {"ok": True, "profile": self._save_legacy_or_profile(user_id, profile)},
        )
        return data.get("profile", {})

    def _legacy_path(self, key: str) -> Any:
        return self.legacy_paths.get(key)

    def _uses_legacy_paths(self) -> bool:
        return any(self.legacy_paths.values())

    def _legacy_or_funds(self, user_id: int) -> list[dict[str, Any]]:
        if self._legacy_path("fund_pool"):
            from fund_trend.fund_pool_store import load_fund_pool

            return load_fund_pool(self._legacy_path("fund_pool"))
        return _local_fund_service(self.db_path).load_fund_pool(user_id)

    def _save_legacy_or_funds(self, user_id: int, funds: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if self._legacy_path("fund_pool"):
            from fund_trend.fund_pool_store import save_fund_pool

            return save_fund_pool(funds, self._legacy_path("fund_pool"))
        return _local_fund_service(self.db_path).save_fund_pool(user_id, funds)

    def _legacy_or_watchlist(self, user_id: int) -> list[dict[str, Any]]:
        if self._legacy_path("watchlist"):
            from fund_trend.watchlist_store import load_watchlist

            return load_watchlist(self._legacy_path("watchlist"))
        if self._uses_legacy_paths():
            return []
        return _local_fund_service(self.db_path).load_watchlist(user_id)

    def _save_legacy_or_watchlist(self, user_id: int, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if self._legacy_path("watchlist"):
            from fund_trend.watchlist_store import save_watchlist

            return save_watchlist(items, self._legacy_path("watchlist"))
        if self._uses_legacy_paths():
            return [dict(item) for item in items if isinstance(item, dict)]
        return _local_fund_service(self.db_path).save_watchlist(user_id, items)

    def _legacy_or_daily_returns(self, user_id: int) -> list[dict[str, Any]]:
        if self._legacy_path("daily_returns"):
            from fund_trend.daily_return_store import load_daily_returns

            return load_daily_returns(self._legacy_path("daily_returns"))
        if self._uses_legacy_paths():
            return []
        return _local_fund_service(self.db_path).load_daily_returns(user_id)

    def _save_legacy_or_daily_returns(self, user_id: int, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if self._legacy_path("daily_returns"):
            from fund_trend.daily_return_store import save_daily_returns

            return save_daily_returns(records, self._legacy_path("daily_returns"))
        if self._uses_legacy_paths():
            return [dict(record) for record in records if isinstance(record, dict)]
        return _local_fund_service(self.db_path).save_daily_returns(user_id, records)

    def _legacy_or_user_memory(self, user_id: int) -> dict[str, Any]:
        if self._legacy_path("user_memory"):
            from fund_trend.user_memory_store import load_user_memory

            return load_user_memory(self._legacy_path("user_memory"))
        if self._uses_legacy_paths():
            from fund_trend.user_memory_store import DEFAULT_USER_MEMORY, normalize_user_memory

            return normalize_user_memory(DEFAULT_USER_MEMORY)
        return _local_fund_service(self.db_path).load_user_memory(user_id)

    def _save_legacy_or_user_memory(self, user_id: int, memory: dict[str, Any]) -> dict[str, Any]:
        if self._legacy_path("user_memory"):
            from fund_trend.user_memory_store import save_user_memory

            return save_user_memory(memory, self._legacy_path("user_memory"))
        if self._uses_legacy_paths():
            from fund_trend.user_memory_store import normalize_user_memory

            return normalize_user_memory(memory)
        return _local_fund_service(self.db_path).save_user_memory(user_id, memory)

    def _legacy_or_profile(self, user_id: int) -> dict[str, Any]:
        if self._legacy_path("profile"):
            from fund_trend.profile_store import load_profile

            return load_profile(self._legacy_path("profile"))
        if self._uses_legacy_paths():
            from fund_trend.profile_store import DEFAULT_PROFILE, normalize_profile

            return normalize_profile(DEFAULT_PROFILE)
        return _local_fund_service(self.db_path).load_profile(user_id)

    def _save_legacy_or_profile(self, user_id: int, profile: dict[str, Any]) -> dict[str, Any]:
        if self._legacy_path("profile"):
            from fund_trend.profile_store import save_profile

            return save_profile(profile, self._legacy_path("profile"))
        if self._uses_legacy_paths():
            from fund_trend.profile_store import normalize_profile

            return normalize_profile(profile)
        return _local_fund_service(self.db_path).save_profile(user_id, profile)

    def analyze_trend(self, fund: dict[str, Any]) -> dict[str, Any] | None:
        data = self._request(
            "POST",
            "/api/analyze/trend",
            json={"fund": fund},
            fallback=lambda: {"ok": True, "analysis": _analysis_to_dict(_local_analytics_service().analyze(fund))},
        )
        analysis = data.get("analysis")
        if not analysis or analysis.get("status") != "ok":
            return None
        return analysis

    def analyze_risk(self, fund: dict[str, Any]) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/analyze/risk",
            json={"fund": fund},
            fallback=lambda: _local_risk(fund),
        )

    def analyze_mode(self, fund: dict[str, Any], mode: str | None = None) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/analyze/mode",
            json={"fund": fund, "mode": mode},
            fallback=lambda: _local_mode(fund, mode),
        )

    def market_fund(self, fund_code: str) -> dict[str, Any]:
        return self._request(
            "GET",
            f"/api/market/fund/{fund_code}",
            fallback=lambda: _local_market(fund_code),
        )

    def fetch_market_fund(self, fund_code: str) -> dict[str, Any]:
        return self.market_fund(fund_code)

    def market_fund_history(self, fund_code: str, days: int = 120) -> dict[str, Any]:
        return self._request(
            "GET",
            f"/api/market/fund/{fund_code}/history",
            params={"days": days},
            fallback=lambda: _local_market_history(fund_code, days),
        )

    def market_tracking(self, fund_code: str, fund_name: str | None = None) -> dict[str, Any]:
        return self._request(
            "GET",
            f"/api/market/tracking/{fund_code}",
            params={"fund_name": fund_name or ""},
            fallback=lambda: _local_tracking(fund_code, fund_name),
        )

    def market_tracking_portfolio(
        self,
        user_id: int | None = None,
        funds: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        params = {"user_id": user_id} if user_id is not None else None
        return self._request(
            "GET",
            "/api/market/tracking/portfolio",
            params=params,
            fallback=lambda: _local_tracking_portfolio(user_id, funds, self.db_path),
        )

    def forecast_tplus(
        self,
        *,
        fund_code: str,
        mode: str | None = None,
        user_id: int | None = None,
        fund: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload = {"fund_code": fund_code, "mode": mode, "user_id": user_id, "fund": fund or {}}
        return self._request(
            "POST",
            "/api/forecast/tplus",
            json=payload,
            fallback=lambda: _local_forecast(payload),
        )

    def llm_explain(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/llm/explain",
            json=payload,
            fallback=lambda: _local_llm(payload),
        )

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        fallback,
    ) -> dict[str, Any]:
        if self.prefer_local:
            return fallback()
        try:
            response = requests.request(
                method,
                f"{self.base_url}{path}",
                params=params,
                json=json,
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
            if isinstance(data, dict):
                return data
        except requests.RequestException:
            if not self.local_fallback:
                raise
        if self.local_fallback:
            return fallback()
        raise RuntimeError(f"FundPilot API returned invalid response for {path}")


def _local_database(db_path: str | Path | None):
    from core.storage.db import default_database

    return default_database(db_path)


def _local_fund_service(db_path: str | Path | None):
    from core.services.fund_service import FundService

    return FundService(_local_database(db_path))


def _local_user_service(db_path: str | Path | None):
    from core.services.user_service import UserService

    return UserService(_local_database(db_path))


def _local_analytics_service():
    from core.services.analytics_service import AnalyticsService

    return AnalyticsService()


def _local_login(username: str, db_path: str | Path | None) -> dict[str, Any]:
    auth = _local_user_service(db_path).login(username)
    return {
        "ok": True,
        "user_id": auth["user_id"],
        "username": auth["username"],
        "display_name": auth["display_name"],
        "token": auth["session_token"],
    }


def _local_login_with_password(username: str, password: str, db_path: str | Path | None) -> dict[str, Any]:
    auth = _local_user_service(db_path).login_with_password(username, password)
    return {
        "ok": True,
        "user_id": auth["user_id"],
        "username": auth["username"],
        "display_name": auth["display_name"],
        "token": auth["session_token"],
    }


def _local_register(username: str, email: str, password: str, confirm_password: str, db_path: str | Path | None) -> dict[str, Any]:
    auth = _local_user_service(db_path).register(username, email, password, confirm_password)
    return {
        "ok": True,
        "user_id": auth["user_id"],
        "username": auth["username"],
        "display_name": auth["display_name"],
        "email": auth.get("email"),
        "token": auth["session_token"],
    }


def _local_logout(token: str | None, db_path: str | Path | None) -> dict[str, Any]:
    _local_user_service(db_path).logout(token)
    return {"ok": True}


def _local_restore_profile(token: str | None, db_path: str | Path | None) -> dict[str, Any]:
    auth = _local_user_service(db_path).restore_session(token)
    if not auth:
        return {"ok": False, "profile": None}
    return {
        "ok": True,
        "profile": {
            "user_id": auth["user_id"],
            "username": auth["username"],
            "display_name": auth["display_name"],
        },
    }


def _local_delete_fund(user_id: int, fund_code: str, db_path: str | Path | None) -> dict[str, Any]:
    _local_fund_service(db_path).delete_fund(user_id, fund_code)
    return {"ok": True, "deleted": fund_code}


def _local_risk(fund: dict[str, Any]) -> dict[str, Any]:
    service = _local_analytics_service()
    analysis = service.analyze(fund)
    return {"ok": True, "risk": service.risk_view(analysis), "analysis": _analysis_to_dict(analysis)}


def _local_mode(fund: dict[str, Any], mode: str | None) -> dict[str, Any]:
    service = _local_analytics_service()
    analysis = service.analyze(fund)
    if analysis is None:
        return {"ok": True, "mode": mode or "balanced", "analysis": _analysis_to_dict(None), "prediction": None}
    prediction = service.prediction_view(analysis, fund, mode=mode)
    return {
        "ok": True,
        "mode": prediction.mode,
        "analysis": _analysis_to_dict(analysis),
        "prediction": _prediction_to_dict(prediction),
    }


def _local_market(fund_code: str) -> dict[str, Any]:
    from core.integrations.market_provider import MarketDataError, get_market_provider, standard_market_response

    try:
        return get_market_provider().get_fund_snapshot(fund_code)
    except MarketDataError:
        return standard_market_response(
            ok=False,
            fund_code=fund_code,
            data_source="none",
            is_real_data=False,
            message="基金数据获取失败，请稍后重试或手动录入",
        )


def _local_market_history(fund_code: str, days: int = 120) -> dict[str, Any]:
    from core.integrations.market_provider import MarketDataError, get_market_provider

    service = _local_analytics_service()
    try:
        history = get_market_provider().get_fund_history(fund_code, days=days)
    except MarketDataError:
        history = []
    structure = service.derive_trend_structure(history)
    is_real_data = bool(history)
    return {
        "ok": is_real_data,
        "fund_code": fund_code,
        "days": days,
        "history": history,
        "data_source": "eastmoney" if is_real_data else "none",
        "is_real_data": is_real_data,
        "structure": structure,
        "message": "" if history else "历史净值数据获取失败",
    }


def _local_tracking(fund_code: str, fund_name: str | None = None) -> dict[str, Any]:
    from core.services.tracking_service import TrackingService

    return TrackingService().get_tracking_snapshot(fund_code, fund_name)


def _local_tracking_portfolio(
    user_id: int | None = None,
    funds: list[dict[str, Any]] | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    from core.services.tracking_service import TrackingService

    fund_pool = funds if funds is not None else _local_fund_service(db_path).load_fund_pool(int(user_id or 1))
    return TrackingService().build_portfolio_tracking(fund_pool)


def _local_forecast(payload: dict[str, Any]) -> dict[str, Any]:
    from core.services.forecast_service import ForecastService

    result = ForecastService(_local_analytics_service()).forecast_tplus(payload.get("fund") or {}, mode=payload.get("mode"))
    return {"ok": True, "fund_code": payload.get("fund_code") or "", **result}


def _local_llm(payload: dict[str, Any]) -> dict[str, Any]:
    from core.integrations.llm_client import get_llm_client

    return get_llm_client().explain(payload)


def _analysis_to_dict(analysis) -> dict[str, Any]:
    if analysis is None:
        return {"status": "insufficient_data", "message": "数据不足，需补充净值或涨跌幅后再分析。"}
    if is_dataclass(analysis):
        data = asdict(analysis)
    else:
        data = dict(analysis)
    data["status"] = "ok"
    return data


def _prediction_to_dict(prediction) -> dict[str, Any]:
    if prediction is None:
        return {}
    if is_dataclass(prediction):
        return asdict(prediction)
    return dict(prediction)
