from __future__ import annotations

from copy import deepcopy
from typing import Any

from core.storage.db import Database, default_database
from core.storage.fund_repo import FundRepository
from fund_trend.profile_store import DEFAULT_PROFILE, build_profile_card, normalize_profile
from fund_trend.user_memory_store import DEFAULT_USER_MEMORY, normalize_user_memory


class FundService:
    def __init__(self, db: Database | None = None):
        self.db = db or default_database()
        self.repo = FundRepository(self.db)

    def load_fund_pool(self, user_id: int) -> list[dict[str, Any]]:
        return self.repo.list_funds(user_id)

    def save_fund_pool(self, user_id: int, funds: list[dict[str, Any]]) -> list[dict[str, Any]]:
        clean = [deepcopy(item) for item in funds if isinstance(item, dict) and item.get("code")]
        return self.repo.replace_funds(user_id, clean)

    def upsert_fund(self, user_id: int, fund: dict[str, Any]) -> dict[str, Any]:
        return self.repo.upsert_fund(user_id, fund)

    def delete_fund(self, user_id: int, code: str) -> None:
        self.repo.delete_fund(user_id, code)

    def load_watchlist(self, user_id: int) -> list[dict[str, Any]]:
        return self.repo.list_watchlist(user_id)

    def save_watchlist(self, user_id: int, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        clean = [deepcopy(item) for item in items if isinstance(item, dict) and (item.get("fund_code") or item.get("code"))]
        return self.repo.replace_watchlist(user_id, clean)

    def upsert_watch_item(self, user_id: int, item: dict[str, Any]) -> dict[str, Any]:
        return self.repo.upsert_watch_item(user_id, item)

    def remove_watch_item(self, user_id: int, fund_code: str) -> None:
        self.repo.remove_watch_item(user_id, fund_code)

    def load_daily_returns(self, user_id: int) -> list[dict[str, Any]]:
        return self.repo.list_daily_returns(user_id)

    def save_daily_returns(self, user_id: int, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        clean = [deepcopy(item) for item in records if isinstance(item, dict)]
        return self.repo.replace_daily_returns(user_id, clean)

    def upsert_daily_return(self, user_id: int, record: dict[str, Any]) -> dict[str, Any]:
        return self.repo.upsert_daily_return(user_id, record)

    def load_user_memory(self, user_id: int) -> dict[str, Any]:
        return normalize_user_memory(self.repo.load_user_memory(user_id, DEFAULT_USER_MEMORY))

    def save_user_memory(self, user_id: int, memory: dict[str, Any]) -> dict[str, Any]:
        clean = normalize_user_memory(memory)
        return self.repo.save_user_memory(user_id, clean)

    def load_profile(self, user_id: int) -> dict[str, Any]:
        profile = normalize_profile(self.repo.load_profile(user_id, DEFAULT_PROFILE))
        if profile and not profile.get("profile_card"):
            profile["profile_card"] = build_profile_card(profile)
        return profile

    def save_profile(self, user_id: int, profile: dict[str, Any]) -> dict[str, Any]:
        clean = normalize_profile(profile)
        clean["profile_card"] = build_profile_card(clean)
        return self.repo.save_profile(user_id, clean)
