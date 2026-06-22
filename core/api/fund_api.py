from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from core.api.deps import get_fund_service
from core.api.schemas import (
    DailyReturnPayload,
    DailyReturnsPayload,
    FundCodePayload,
    FundPayload,
    FundPoolPayload,
    UserMemoryPayload,
    UserProfilePayload,
    WatchCodePayload,
    WatchItemPayload,
    WatchlistPayload,
)
from core.services.fund_service import FundService


router = APIRouter(prefix="/api/funds", tags=["funds"])


@router.get("")
def list_funds(user_id: int = Query(...), service: FundService = Depends(get_fund_service)):
    return {"ok": True, "funds": service.load_fund_pool(user_id)}


@router.post("/add")
def add_fund(payload: FundPayload, service: FundService = Depends(get_fund_service)):
    fund = service.upsert_fund(payload.user_id, payload.fund)
    return {"ok": True, "fund": fund}


@router.post("/replace")
def replace_funds(payload: FundPoolPayload, service: FundService = Depends(get_fund_service)):
    return {"ok": True, "funds": service.save_fund_pool(payload.user_id, payload.funds)}


@router.post("/update")
def update_fund(payload: FundPayload, service: FundService = Depends(get_fund_service)):
    fund = service.upsert_fund(payload.user_id, payload.fund)
    return {"ok": True, "fund": fund}


@router.post("/delete")
def delete_fund(payload: FundCodePayload, service: FundService = Depends(get_fund_service)):
    service.delete_fund(payload.user_id, payload.fund_code)
    return {"ok": True, "deleted": payload.fund_code}


@router.get("/watchlist")
def list_watchlist(user_id: int = Query(...), service: FundService = Depends(get_fund_service)):
    return {"ok": True, "watchlist": service.load_watchlist(user_id)}


@router.post("/watchlist/add")
def add_watch_item(payload: WatchItemPayload, service: FundService = Depends(get_fund_service)):
    return {"ok": True, "item": service.upsert_watch_item(payload.user_id, payload.item)}


@router.post("/watchlist/replace")
def replace_watchlist(payload: WatchlistPayload, service: FundService = Depends(get_fund_service)):
    return {"ok": True, "watchlist": service.save_watchlist(payload.user_id, payload.items)}


@router.post("/watchlist/delete")
def delete_watch_item(payload: WatchCodePayload, service: FundService = Depends(get_fund_service)):
    service.remove_watch_item(payload.user_id, payload.fund_code)
    return {"ok": True, "deleted": payload.fund_code}


@router.get("/daily-returns")
def list_daily_returns(user_id: int = Query(...), service: FundService = Depends(get_fund_service)):
    return {"ok": True, "daily_returns": service.load_daily_returns(user_id)}


@router.post("/daily-returns/add")
def add_daily_return(payload: DailyReturnPayload, service: FundService = Depends(get_fund_service)):
    return {"ok": True, "record": service.upsert_daily_return(payload.user_id, payload.record)}


@router.post("/daily-returns/replace")
def replace_daily_returns(payload: DailyReturnsPayload, service: FundService = Depends(get_fund_service)):
    return {"ok": True, "daily_returns": service.save_daily_returns(payload.user_id, payload.records)}


@router.get("/memory")
def get_user_memory(user_id: int = Query(...), service: FundService = Depends(get_fund_service)):
    return {"ok": True, "memory": service.load_user_memory(user_id)}


@router.post("/memory")
def save_user_memory(payload: UserMemoryPayload, service: FundService = Depends(get_fund_service)):
    return {"ok": True, "memory": service.save_user_memory(payload.user_id, payload.memory)}


@router.get("/profile")
def get_profile(user_id: int = Query(...), service: FundService = Depends(get_fund_service)):
    return {"ok": True, "profile": service.load_profile(user_id)}


@router.post("/profile")
def save_profile(payload: UserProfilePayload, service: FundService = Depends(get_fund_service)):
    return {"ok": True, "profile": service.save_profile(payload.user_id, payload.profile)}


@router.get("/{fund_code}")
def get_fund(fund_code: str, user_id: int = Query(...), service: FundService = Depends(get_fund_service)):
    fund = next((item for item in service.load_fund_pool(user_id) if item.get("code") == fund_code), None)
    if fund is None:
        raise HTTPException(status_code=404, detail="基金不存在")
    return {"ok": True, "fund": fund}
