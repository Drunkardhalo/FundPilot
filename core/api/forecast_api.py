from __future__ import annotations

from fastapi import APIRouter, Depends

from core.api.deps import get_forecast_service, get_fund_service
from core.api.schemas import ForecastPayload
from core.services.forecast_service import ForecastService
from core.services.fund_service import FundService


router = APIRouter(tags=["forecast"])


@router.post("/api/forecast/tplus")
def forecast_tplus(
    payload: ForecastPayload,
    service: ForecastService = Depends(get_forecast_service),
    fund_service: FundService = Depends(get_fund_service),
):
    fund = dict(payload.fund or {})
    if not fund and payload.user_id is not None and payload.fund_code:
        fund = next(
            (
                item
                for item in fund_service.load_fund_pool(payload.user_id)
                if str(item.get("code") or item.get("fund_code") or "") == payload.fund_code
            ),
            {},
        )
    if payload.fund_code and not fund.get("code"):
        fund["code"] = payload.fund_code
    result = service.forecast_tplus(fund, mode=payload.mode)
    return {"ok": True, "fund_code": payload.fund_code or fund.get("code") or "", **result}
