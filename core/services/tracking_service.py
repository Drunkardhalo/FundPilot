from __future__ import annotations

from datetime import datetime
from typing import Any

from core.integrations.market_provider import get_market_provider
from fund_trend.fund_store import parse_optional_float


MANUAL_TRACKING_MAPPING: dict[str, dict[str, Any]] = {
    "021580": {
        "tracking_index_name": "CS人工智",
        "tracking_index_code": None,
        "theme": "人工智能",
        "data_source": "manual_mapping",
        "confidence": "medium",
    },
    "006502": {
        "tracking_index_name": "半导体 / 集成电路相关指数",
        "tracking_index_code": None,
        "theme": "半导体",
        "data_source": "manual_mapping",
        "confidence": "medium",
    },
    "270042": {
        "tracking_index_name": "纳斯达克100",
        "tracking_index_code": None,
        "theme": "纳指100",
        "data_source": "manual_mapping",
        "confidence": "medium",
    },
}

KEYWORD_TRACKING_MAPPING: tuple[tuple[tuple[str, ...], dict[str, Any]], ...] = (
    (
        ("人工智能", "AI", "智能"),
        {
            "tracking_index_name": "CS人工智",
            "tracking_index_code": None,
            "theme": "人工智能",
            "data_source": "manual_mapping",
            "confidence": "low",
        },
    ),
    (
        ("半导体", "集成电路", "芯片"),
        {
            "tracking_index_name": "半导体 / 集成电路相关指数",
            "tracking_index_code": None,
            "theme": "半导体",
            "data_source": "manual_mapping",
            "confidence": "low",
        },
    ),
    (
        ("纳斯达克", "纳指", "NASDAQ"),
        {
            "tracking_index_name": "纳斯达克100",
            "tracking_index_code": None,
            "theme": "纳指100",
            "data_source": "manual_mapping",
            "confidence": "low",
        },
    ),
)


class TrackingService:
    def __init__(self, provider: Any | None = None):
        self.provider = provider or get_market_provider()

    def resolve_tracking_index(self, fund_code: str, fund_name: str | None = None) -> dict[str, Any]:
        code = _normalize_code(fund_code)
        profile_mapping = self._resolve_from_provider_profile(code, fund_name)
        if profile_mapping:
            return _tracking_response(code, fund_name, ok=True, **profile_mapping)

        if code in MANUAL_TRACKING_MAPPING:
            return _tracking_response(code, fund_name, ok=True, **MANUAL_TRACKING_MAPPING[code])

        name = str(fund_name or "")
        upper_name = name.upper()
        for keywords, mapping in KEYWORD_TRACKING_MAPPING:
            if any(keyword.upper() in upper_name for keyword in keywords):
                return _tracking_response(code, fund_name, ok=True, **mapping)

        return _tracking_response(
            code,
            fund_name,
            ok=False,
            tracking_index_name="暂无跟踪指数",
            tracking_index_code=None,
            theme=None,
            data_source="none",
            confidence="none",
            message="暂无跟踪指数",
        )

    def get_tracking_snapshot(self, fund_code: str, fund_name: str | None = None) -> dict[str, Any]:
        resolved = self.resolve_tracking_index(fund_code, fund_name)
        if not resolved.get("ok"):
            return {
                **resolved,
                "latest": None,
                "change_pct": None,
                "update_time": None,
                "is_real_data": False,
            }

        market_snapshot = self._fetch_index_snapshot(resolved)
        is_real_data = bool(market_snapshot.get("ok") and market_snapshot.get("is_real_data") and market_snapshot.get("change_pct") is not None)
        data_source = market_snapshot.get("data_source") if is_real_data else resolved.get("data_source") or "manual_mapping"
        confidence = "high" if is_real_data else resolved.get("confidence") or "medium"
        return {
            **resolved,
            "latest": market_snapshot.get("latest"),
            "change_pct": parse_optional_float(market_snapshot.get("change_pct")),
            "update_time": market_snapshot.get("update_time"),
            "data_source": data_source,
            "market_data_source": market_snapshot.get("data_source"),
            "is_real_data": is_real_data,
            "confidence": confidence,
            "message": "" if is_real_data else market_snapshot.get("message") or "暂无实时数据",
        }

    def build_portfolio_tracking(self, funds: list[dict[str, Any]]) -> dict[str, Any]:
        snapshots: list[dict[str, Any]] = []
        included_items: list[dict[str, Any]] = []
        missing_items: list[dict[str, Any]] = []
        weighted_change = 0.0
        total_holding_amount = 0.0
        latest_update = ""

        for fund in funds:
            if not isinstance(fund, dict):
                continue
            code = str(fund.get("code") or fund.get("fund_code") or "").strip()
            name = str(fund.get("name") or fund.get("fund_name") or "").strip()
            snapshot = self.get_tracking_snapshot(code, name)
            snapshots.append(snapshot)
            holding_amount = parse_optional_float(fund.get("holding_amount") or fund.get("position")) or 0.0
            change_pct = parse_optional_float(snapshot.get("change_pct"))
            if snapshot.get("is_real_data") and change_pct is not None and holding_amount > 0:
                weighted_change += holding_amount * change_pct
                total_holding_amount += holding_amount
                included_items.append(
                    {
                        "fund_code": code,
                        "fund_name": name,
                        "holding_amount": holding_amount,
                        "tracking_index_name": snapshot.get("tracking_index_name"),
                        "change_pct": change_pct,
                    }
                )
                update_time = str(snapshot.get("update_time") or "")
                if update_time > latest_update:
                    latest_update = update_time
            else:
                missing_items.append(
                    {
                        "fund_code": code,
                        "fund_name": name,
                        "tracking_index_name": snapshot.get("tracking_index_name"),
                        "reason": _missing_reason(snapshot, holding_amount),
                    }
                )

        estimated_change_pct = round(weighted_change / total_holding_amount, 4) if total_holding_amount else None
        estimated_profit = round(total_holding_amount * estimated_change_pct / 100, 2) if estimated_change_pct is not None else None
        up_count = sum(1 for item in included_items if (parse_optional_float(item.get("change_pct")) or 0.0) > 0)
        down_count = sum(1 for item in included_items if (parse_optional_float(item.get("change_pct")) or 0.0) < 0)

        return {
            "ok": True,
            "snapshots": snapshots,
            "included_items": included_items,
            "missing_items": missing_items,
            "portfolio_estimated_change_pct": estimated_change_pct,
            "portfolio_estimated_profit": estimated_profit,
            "total_holding_amount": round(total_holding_amount, 2),
            "up_count": up_count,
            "down_count": down_count,
            "flat_count": max(0, len(included_items) - up_count - down_count),
            "update_time": latest_update or datetime.now().strftime("%Y-%m-%d %H:%M"),
            "message": "跟踪指数为盘中参考，不等于基金最终净值。",
        }

    def _resolve_from_provider_profile(self, fund_code: str, fund_name: str | None) -> dict[str, Any] | None:
        profile_getter = getattr(self.provider, "get_fund_profile", None)
        if not profile_getter:
            return None
        try:
            profile = profile_getter(fund_code)
        except Exception:
            return None
        if not isinstance(profile, dict):
            return None
        index_name = profile.get("tracking_index_name") or profile.get("tracking_index")
        if not index_name:
            return None
        return {
            "tracking_index_name": index_name,
            "tracking_index_code": profile.get("tracking_index_code"),
            "theme": profile.get("theme"),
            "data_source": profile.get("data_source") or getattr(self.provider, "data_source", "provider_profile"),
            "confidence": "high",
        }

    def _fetch_index_snapshot(self, resolved: dict[str, Any]) -> dict[str, Any]:
        getter = getattr(self.provider, "get_tracking_index_snapshot", None)
        if not getter:
            return {"ok": False, "message": "暂无实时数据", "is_real_data": False}
        try:
            return getter(
                index_code=resolved.get("tracking_index_code"),
                index_name=resolved.get("tracking_index_name"),
                theme=resolved.get("theme"),
            )
        except Exception:
            return {"ok": False, "message": "跟踪指数实时数据获取失败", "is_real_data": False}


def resolve_tracking_index(fund_code: str, fund_name: str | None = None) -> dict[str, Any]:
    return TrackingService().resolve_tracking_index(fund_code, fund_name)


def get_tracking_snapshot(fund_code: str, fund_name: str | None = None) -> dict[str, Any]:
    return TrackingService().get_tracking_snapshot(fund_code, fund_name)


def _tracking_response(
    fund_code: str,
    fund_name: str | None,
    *,
    ok: bool,
    tracking_index_name: str | None,
    tracking_index_code: str | None,
    theme: str | None,
    data_source: str,
    confidence: str,
    message: str = "",
) -> dict[str, Any]:
    return {
        "ok": bool(ok),
        "fund_code": fund_code,
        "fund_name": fund_name or "",
        "tracking_index_name": tracking_index_name,
        "tracking_index_code": tracking_index_code,
        "theme": theme,
        "data_source": data_source,
        "confidence": confidence,
        "message": message,
    }


def _normalize_code(fund_code: str) -> str:
    return "".join(ch for ch in str(fund_code or "") if ch.isdigit())


def _missing_reason(snapshot: dict[str, Any], holding_amount: float) -> str:
    if holding_amount <= 0:
        return "缺少持仓金额"
    if not snapshot.get("tracking_index_name") or snapshot.get("tracking_index_name") == "暂无跟踪指数":
        return "暂无跟踪指数"
    if not snapshot.get("is_real_data"):
        return snapshot.get("message") or "暂无实时数据"
    return "实时涨跌数据缺失"
