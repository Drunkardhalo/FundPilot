from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str | None = None


class RegisterRequest(BaseModel):
    username: str
    email: str
    password: str
    confirm_password: str


class TokenRequest(BaseModel):
    token: str | None = None


class FundPayload(BaseModel):
    user_id: int
    fund: dict[str, Any] = Field(default_factory=dict)


class FundCodePayload(BaseModel):
    user_id: int
    fund_code: str


class FundPoolPayload(BaseModel):
    user_id: int
    funds: list[dict[str, Any]] = Field(default_factory=list)


class UserPayload(BaseModel):
    user_id: int


class WatchItemPayload(BaseModel):
    user_id: int
    item: dict[str, Any] = Field(default_factory=dict)


class WatchCodePayload(BaseModel):
    user_id: int
    fund_code: str


class WatchlistPayload(BaseModel):
    user_id: int
    items: list[dict[str, Any]] = Field(default_factory=list)


class DailyReturnPayload(BaseModel):
    user_id: int
    record: dict[str, Any] = Field(default_factory=dict)


class DailyReturnsPayload(BaseModel):
    user_id: int
    records: list[dict[str, Any]] = Field(default_factory=list)


class UserMemoryPayload(BaseModel):
    user_id: int
    memory: dict[str, Any] = Field(default_factory=dict)


class UserProfilePayload(BaseModel):
    user_id: int
    profile: dict[str, Any] = Field(default_factory=dict)


class AnalysisPayload(BaseModel):
    fund: dict[str, Any] = Field(default_factory=dict)
    mode: str | None = None


class ForecastPayload(BaseModel):
    fund_code: str = ""
    mode: str | None = "balanced"
    user_id: int | None = None
    fund: dict[str, Any] = Field(default_factory=dict)


class LLMPayload(BaseModel):
    fund: dict[str, Any] = Field(default_factory=dict)
    risk_score: int | float | None = None
    mode: str | None = None
