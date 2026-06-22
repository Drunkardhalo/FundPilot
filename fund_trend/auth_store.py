from __future__ import annotations

import re
from copy import deepcopy
from pathlib import Path
from typing import Any

from fund_trend.json_store import DATA_DIR, load_json, save_json


AUTH_SESSION_PATH = DATA_DIR / "user_session.json"
USERS_DIR = DATA_DIR / "users"

DEFAULT_AUTH_SESSION: dict[str, Any] = {
    "logged_in": False,
    "username": "",
    "display_name": "",
}


def load_auth_session(path: str | Path = AUTH_SESSION_PATH) -> dict[str, Any]:
    data = load_json(path, DEFAULT_AUTH_SESSION)
    if not isinstance(data, dict):
        save_json(path, DEFAULT_AUTH_SESSION)
        return deepcopy(DEFAULT_AUTH_SESSION)
    return normalize_auth_session(data)


def save_auth_session(username: str, path: str | Path = AUTH_SESSION_PATH) -> dict[str, Any]:
    display_name = str(username or "").strip()
    safe_name = sanitize_username(display_name)
    if not safe_name:
        raise ValueError("请输入用户名")
    session = {
        "logged_in": True,
        "username": safe_name,
        "display_name": display_name or safe_name,
    }
    user_data_dir(safe_name).mkdir(parents=True, exist_ok=True)
    save_json(path, session)
    return session


def clear_auth_session(path: str | Path = AUTH_SESSION_PATH) -> dict[str, Any]:
    save_json(path, DEFAULT_AUTH_SESSION)
    return deepcopy(DEFAULT_AUTH_SESSION)


def normalize_auth_session(data: dict[str, Any]) -> dict[str, Any]:
    username = sanitize_username(data.get("username") or data.get("display_name") or "")
    if not data.get("logged_in") or not username:
        return deepcopy(DEFAULT_AUTH_SESSION)
    normalized = {
        "logged_in": True,
        "username": username,
        "display_name": str(data.get("display_name") or username).strip(),
    }
    if data.get("session_token"):
        normalized["session_token"] = str(data["session_token"])
    if data.get("user_id") is not None:
        normalized["user_id"] = data.get("user_id")
    return normalized


def sanitize_username(username: str) -> str:
    cleaned = str(username or "").strip().lower()
    cleaned = re.sub(r"[^a-z0-9_\-\u4e00-\u9fff]+", "_", cleaned)
    return cleaned.strip("._-")[:48]


def user_data_dir(username: str) -> Path:
    safe_name = sanitize_username(username)
    if not safe_name:
        raise ValueError("用户名不能为空")
    return USERS_DIR / safe_name


def user_data_path(username: str, filename: str) -> Path:
    path = user_data_dir(username) / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    return path
