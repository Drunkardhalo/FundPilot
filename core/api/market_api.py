from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from core.api.deps import get_fund_service, get_tracking_service
from core.integrations.market_provider import MarketDataError, get_market_provider, standard_market_response
from core.services.analytics_service import AnalyticsService
from core.services.fund_service import FundService
from core.services.tracking_service import TrackingService


router = APIRouter(tags=["market"])


@router.get("/api/market/fund/{code}")
def market_fund(code: str):
    try:
        return get_market_provider().get_fund_snapshot(code)
    except MarketDataError:
        return standard_market_response(
            ok=False,
            fund_code=code,
            data_source="none",
            is_real_data=False,
            message="基金数据获取失败，请稍后重试或手动录入",
        )


@router.get("/api/market/fund/{code}/history")
def market_fund_history(code: str, days: int = 120):
    try:
        history = get_market_provider().get_fund_history(code, days=days)
    except MarketDataError:
        history = []
    structure = AnalyticsService().derive_trend_structure(history)
    is_real_data = bool(history)
    return {
        "ok": is_real_data,
        "fund_code": code,
        "days": days,
        "history": history,
        "data_source": "eastmoney" if is_real_data else "none",
        "is_real_data": is_real_data,
        "structure": structure,
        "message": "" if history else "历史净值数据获取失败",
    }


@router.get("/api/market/tracking/portfolio")
def market_tracking_portfolio(
    user_id: int = Query(...),
    service: TrackingService = Depends(get_tracking_service),
    fund_service: FundService = Depends(get_fund_service),
):
    funds = fund_service.load_fund_pool(user_id)
    return service.build_portfolio_tracking(funds)


@router.get("/api/market/tracking/{fund_code}")
def market_tracking(
    fund_code: str,
    fund_name: str = Query("", alias="fund_name"),
    service: TrackingService = Depends(get_tracking_service),
):
    return service.get_tracking_snapshot(fund_code, fund_name)
