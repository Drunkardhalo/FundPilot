from __future__ import annotations

from fastapi import APIRouter, Depends

from core.api.deps import get_user_service
from core.api.schemas import LoginRequest, RegisterRequest, TokenRequest
from core.services.user_service import UserService


router = APIRouter(tags=["users"])


@router.post("/api/auth/login")
def login(payload: LoginRequest, service: UserService = Depends(get_user_service)):
    try:
        auth = service.login_with_password(payload.username, payload.password) if payload.password else service.login(payload.username)
    except ValueError as exc:
        return {"ok": False, "message": str(exc)}
    return {
        "ok": True,
        "user_id": auth["user_id"],
        "username": auth["username"],
        "display_name": auth["display_name"],
        "token": auth["session_token"],
    }


@router.post("/api/auth/register")
def register(payload: RegisterRequest, service: UserService = Depends(get_user_service)):
    try:
        auth = service.register(payload.username, payload.email, payload.password, payload.confirm_password)
    except ValueError as exc:
        return {"ok": False, "message": str(exc)}
    return {
        "ok": True,
        "user_id": auth["user_id"],
        "username": auth["username"],
        "display_name": auth["display_name"],
        "email": auth.get("email"),
        "token": auth["session_token"],
    }


@router.post("/api/auth/logout")
def logout(payload: TokenRequest, service: UserService = Depends(get_user_service)):
    service.logout(payload.token)
    return {"ok": True}


@router.get("/api/user/profile")
def user_profile(token: str | None = None, service: UserService = Depends(get_user_service)):
    auth = service.restore_session(token)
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
