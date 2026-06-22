from __future__ import annotations

import base64
import hashlib
import hmac
import os
from typing import Any

from core.storage.db import Database, default_database
from core.storage.user_repo import UserRepository


class UserService:
    def __init__(self, db: Database | None = None):
        self.db = db or default_database()
        self.users = UserRepository(self.db)

    def login(self, username: str) -> dict[str, Any]:
        user = self.users.get_or_create_user(username, display_name=username.strip())
        self.users.mark_login(int(user["id"]))
        session = self.users.create_session(int(user["id"]))
        return {
            "logged_in": True,
            "user_id": int(user["id"]),
            "username": user["username"],
            "display_name": user["display_name"],
            "session_token": session["token"],
        }

    def register(self, username: str, email: str, password: str, confirm_password: str) -> dict[str, Any]:
        if password != confirm_password:
            raise ValueError("两次输入的密码不一致")
        if len(password or "") < 6:
            raise ValueError("密码至少需要 6 位")
        user = self.users.create_user(
            username=username,
            email=email,
            password_hash=hash_password(password),
            display_name=username.strip(),
        )
        self.users.mark_login(int(user["id"]))
        session = self.users.create_session(int(user["id"]))
        return {
            "logged_in": True,
            "user_id": int(user["id"]),
            "username": user["username"],
            "display_name": user["display_name"],
            "email": user.get("email"),
            "session_token": session["token"],
        }

    def login_with_password(self, login: str, password: str) -> dict[str, Any]:
        user = self.users.get_user_by_login(login)
        if not user or not user.get("password_hash") or not verify_password(password, user["password_hash"]):
            raise ValueError("用户名/邮箱或密码不正确")
        self.users.mark_login(int(user["id"]))
        session = self.users.create_session(int(user["id"]))
        return {
            "logged_in": True,
            "user_id": int(user["id"]),
            "username": user["username"],
            "display_name": user["display_name"],
            "email": user.get("email"),
            "session_token": session["token"],
        }

    def restore_session(self, token: str | None) -> dict[str, Any] | None:
        if not token:
            return None
        session = self.users.get_active_session(token)
        if not session:
            return None
        return {
            "logged_in": True,
            "user_id": int(session["user_id"]),
            "username": session["username"],
            "display_name": session["display_name"],
            "session_token": session["token"],
        }

    def logout(self, token: str | None) -> None:
        if token:
            self.users.deactivate_session(token)


def hash_password(password: str, *, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return "pbkdf2_sha256$200000$" + base64.b64encode(salt).decode("ascii") + "$" + base64.b64encode(digest).decode("ascii")


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations, salt_b64, digest_b64 = stored_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64.encode("ascii"))
        expected = base64.b64decode(digest_b64.encode("ascii"))
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iterations))
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False
