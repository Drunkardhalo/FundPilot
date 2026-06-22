from __future__ import annotations

import secrets
from typing import Any

from core.storage.db import Database
from fund_trend.auth_store import sanitize_username


class UserRepository:
    def __init__(self, db: Database):
        self.db = db

    def get_or_create_user(self, username: str, display_name: str | None = None) -> dict[str, Any]:
        safe_name = sanitize_username(username)
        if not safe_name:
            raise ValueError("请输入用户名")
        name = (display_name or username or safe_name).strip()
        with self.db.connect() as connection:
            row = connection.execute("SELECT * FROM users WHERE username = ?", (safe_name,)).fetchone()
            if row is None:
                connection.execute(
                    "INSERT INTO users (username, display_name) VALUES (?, ?)",
                    (safe_name, name),
                )
                row = connection.execute("SELECT * FROM users WHERE username = ?", (safe_name,)).fetchone()
            elif row["display_name"] != name and name:
                connection.execute(
                    "UPDATE users SET display_name = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (name, row["id"]),
                )
                row = connection.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()
        return dict(row)

    def create_user(
        self,
        *,
        username: str,
        email: str,
        password_hash: str,
        display_name: str | None = None,
    ) -> dict[str, Any]:
        safe_name = sanitize_username(username)
        if not safe_name:
            raise ValueError("请输入用户名")
        clean_email = str(email or "").strip().lower()
        if not clean_email:
            raise ValueError("请输入邮箱")
        with self.db.connect() as connection:
            existing = connection.execute(
                "SELECT * FROM users WHERE username = ? OR email = ?",
                (safe_name, clean_email),
            ).fetchone()
            if existing:
                raise ValueError("用户名或邮箱已存在")
            connection.execute(
                "INSERT INTO users (username, display_name, email, password_hash) VALUES (?, ?, ?, ?)",
                (safe_name, (display_name or username or safe_name).strip(), clean_email, password_hash),
            )
            row = connection.execute("SELECT * FROM users WHERE username = ?", (safe_name,)).fetchone()
        return dict(row)

    def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        safe_name = sanitize_username(username)
        with self.db.connect() as connection:
            row = connection.execute("SELECT * FROM users WHERE username = ?", (safe_name,)).fetchone()
        return dict(row) if row else None

    def get_user_by_login(self, login: str) -> dict[str, Any] | None:
        value = str(login or "").strip()
        safe_name = sanitize_username(value)
        clean_email = value.lower()
        with self.db.connect() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE username = ? OR email = ?",
                (safe_name, clean_email),
            ).fetchone()
        return dict(row) if row else None

    def mark_login(self, user_id: int) -> None:
        with self.db.connect() as connection:
            connection.execute(
                "UPDATE users SET last_login_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (user_id,),
            )

    def create_session(self, user_id: int) -> dict[str, Any]:
        token = secrets.token_urlsafe(24)
        with self.db.connect() as connection:
            connection.execute(
                "INSERT INTO sessions (user_id, token, active) VALUES (?, ?, 1)",
                (user_id, token),
            )
            row = connection.execute("SELECT * FROM sessions WHERE token = ?", (token,)).fetchone()
        return dict(row)

    def get_active_session(self, token: str) -> dict[str, Any] | None:
        with self.db.connect() as connection:
            row = connection.execute(
                """
                SELECT sessions.*, users.username, users.display_name
                FROM sessions
                JOIN users ON users.id = sessions.user_id
                WHERE sessions.token = ? AND sessions.active = 1
                """,
                (token,),
            ).fetchone()
        return dict(row) if row else None

    def deactivate_session(self, token: str) -> None:
        with self.db.connect() as connection:
            connection.execute(
                "UPDATE sessions SET active = 0, updated_at = CURRENT_TIMESTAMP WHERE token = ?",
                (token,),
            )
