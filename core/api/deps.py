from __future__ import annotations

import os
from pathlib import Path

from core.services.analytics_service import AnalyticsService
from core.services.forecast_service import ForecastService
from core.services.fund_service import FundService
from core.services.tracking_service import TrackingService
from core.services.user_service import UserService
from core.storage.db import DEFAULT_DB_PATH, default_database


def get_db_path() -> Path:
    return Path(os.getenv("FUNDPILOT_DB_PATH", str(DEFAULT_DB_PATH)))


def get_user_service() -> UserService:
    return UserService(default_database(get_db_path()))


def get_fund_service() -> FundService:
    return FundService(default_database(get_db_path()))


def get_analytics_service() -> AnalyticsService:
    return AnalyticsService()


def get_forecast_service() -> ForecastService:
    return ForecastService(get_analytics_service())


def get_tracking_service() -> TrackingService:
    return TrackingService()
