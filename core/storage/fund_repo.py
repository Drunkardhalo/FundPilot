from __future__ import annotations

from copy import deepcopy
from datetime import date
from typing import Any

from core.storage.db import Database, decode_json, encode_json


class FundRepository:
    def __init__(self, db: Database):
        self.db = db

    def list_funds(self, user_id: int) -> list[dict[str, Any]]:
        with self.db.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM funds WHERE user_id = ? ORDER BY id ASC",
                (user_id,),
            ).fetchall()
        return [self._row_to_fund(row) for row in rows]

    def upsert_fund(self, user_id: int, fund: dict[str, Any]) -> dict[str, Any]:
        clean = deepcopy(fund)
        code = str(clean.get("code") or "").strip()
        if not code:
            raise ValueError("基金代码不能为空")
        clean["code"] = code
        clean["name"] = str(clean.get("name") or "待确认").strip()
        clean["confirmed"] = bool(clean.get("confirmed", True))
        payload = encode_json(clean)
        with self.db.connect() as connection:
            connection.execute(
                """
                INSERT INTO funds (user_id, code, name, theme, payload, confirmed)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, code) DO UPDATE SET
                    name = excluded.name,
                    theme = excluded.theme,
                    payload = excluded.payload,
                    confirmed = excluded.confirmed,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    user_id,
                    code,
                    clean["name"],
                    clean.get("theme"),
                    payload,
                    1 if clean["confirmed"] else 0,
                ),
            )
            row = connection.execute(
                "SELECT * FROM funds WHERE user_id = ? AND code = ?",
                (user_id, code),
            ).fetchone()
        return self._row_to_fund(row)

    def replace_funds(self, user_id: int, funds: list[dict[str, Any]]) -> list[dict[str, Any]]:
        with self.db.connect() as connection:
            connection.execute("DELETE FROM funds WHERE user_id = ?", (user_id,))
        for fund in funds:
            if fund.get("code"):
                self.upsert_fund(user_id, fund)
        return self.list_funds(user_id)

    def delete_fund(self, user_id: int, code: str) -> None:
        with self.db.connect() as connection:
            connection.execute("DELETE FROM funds WHERE user_id = ? AND code = ?", (user_id, code))

    def list_watchlist(self, user_id: int) -> list[dict[str, Any]]:
        with self.db.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM watchlist WHERE user_id = ? ORDER BY id ASC",
                (user_id,),
            ).fetchall()
        return [self._row_to_watch_item(row) for row in rows]

    def upsert_watch_item(self, user_id: int, item: dict[str, Any]) -> dict[str, Any]:
        clean = deepcopy(item)
        code = str(clean.get("fund_code") or clean.get("code") or "").strip()
        if not code:
            raise ValueError("基金代码不能为空")
        clean["fund_code"] = code
        clean["fund_name"] = str(clean.get("fund_name") or clean.get("name") or "待确认").strip()
        clean["category"] = clean.get("category") or clean.get("theme") or "主题待确认"
        clean["status"] = clean.get("status") or "watching"
        clean["reason"] = clean.get("reason") or "适合进一步观察"
        clean["notes"] = clean.get("notes") or ""
        payload = encode_json(clean)
        with self.db.connect() as connection:
            connection.execute(
                """
                INSERT INTO watchlist (user_id, fund_code, fund_name, category, reason, status, notes, payload)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, fund_code) DO UPDATE SET
                    fund_name = excluded.fund_name,
                    category = excluded.category,
                    reason = excluded.reason,
                    status = excluded.status,
                    notes = excluded.notes,
                    payload = excluded.payload,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    user_id,
                    code,
                    clean["fund_name"],
                    clean["category"],
                    clean["reason"],
                    clean["status"],
                    clean["notes"],
                    payload,
                ),
            )
            row = connection.execute(
                "SELECT * FROM watchlist WHERE user_id = ? AND fund_code = ?",
                (user_id, code),
            ).fetchone()
        return self._row_to_watch_item(row)

    def replace_watchlist(self, user_id: int, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        with self.db.connect() as connection:
            connection.execute("DELETE FROM watchlist WHERE user_id = ?", (user_id,))
        for item in items:
            if item.get("fund_code") or item.get("code"):
                self.upsert_watch_item(user_id, item)
        return self.list_watchlist(user_id)

    def remove_watch_item(self, user_id: int, fund_code: str) -> None:
        with self.db.connect() as connection:
            connection.execute(
                "DELETE FROM watchlist WHERE user_id = ? AND fund_code = ?",
                (user_id, fund_code),
            )

    def save_fund_record(self, user_id: int, fund_code: str, record: dict[str, Any]) -> dict[str, Any]:
        record_date = str(record.get("date") or record.get("record_date") or date.today().isoformat())
        payload = encode_json(record)
        with self.db.connect() as connection:
            connection.execute(
                """
                INSERT INTO fund_records (user_id, fund_code, record_date, payload)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id, fund_code, record_date) DO UPDATE SET
                    payload = excluded.payload,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (user_id, fund_code, record_date, payload),
            )
        return record

    def list_daily_returns(self, user_id: int) -> list[dict[str, Any]]:
        with self.db.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM daily_returns WHERE user_id = ? ORDER BY record_date ASC",
                (user_id,),
            ).fetchall()
        return [decode_json(row["payload"], {}) for row in rows]

    def replace_daily_returns(self, user_id: int, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        with self.db.connect() as connection:
            connection.execute("DELETE FROM daily_returns WHERE user_id = ?", (user_id,))
        for record in records:
            self.upsert_daily_return(user_id, record)
        return self.list_daily_returns(user_id)

    def upsert_daily_return(self, user_id: int, record: dict[str, Any]) -> dict[str, Any]:
        record_date = str(record.get("date") or record.get("record_date") or date.today().isoformat())
        clean = deepcopy(record)
        clean["date"] = record_date
        payload = encode_json(clean)
        with self.db.connect() as connection:
            connection.execute(
                """
                INSERT INTO daily_returns (user_id, record_date, payload)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id, record_date) DO UPDATE SET
                    payload = excluded.payload,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (user_id, record_date, payload),
            )
        return clean

    def load_user_memory(self, user_id: int, default: dict[str, Any]) -> dict[str, Any]:
        with self.db.connect() as connection:
            row = connection.execute(
                "SELECT payload FROM user_memory WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        if row is None:
            return deepcopy(default)
        return decode_json(row["payload"], deepcopy(default))

    def save_user_memory(self, user_id: int, memory: dict[str, Any]) -> dict[str, Any]:
        payload = encode_json(memory)
        with self.db.connect() as connection:
            connection.execute(
                """
                INSERT INTO user_memory (user_id, payload)
                VALUES (?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    payload = excluded.payload,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (user_id, payload),
            )
        return memory

    def load_profile(self, user_id: int, default: dict[str, Any]) -> dict[str, Any]:
        with self.db.connect() as connection:
            row = connection.execute(
                "SELECT payload FROM user_profiles WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        if row is None:
            return deepcopy(default)
        return decode_json(row["payload"], deepcopy(default))

    def save_profile(self, user_id: int, profile: dict[str, Any]) -> dict[str, Any]:
        payload = encode_json(profile)
        with self.db.connect() as connection:
            connection.execute(
                """
                INSERT INTO user_profiles (user_id, payload)
                VALUES (?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    payload = excluded.payload,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (user_id, payload),
            )
        return profile

    def _row_to_fund(self, row: Any) -> dict[str, Any]:
        payload = decode_json(row["payload"], {})
        payload.setdefault("code", row["code"])
        payload.setdefault("name", row["name"])
        if row["theme"] is not None:
            payload.setdefault("theme", row["theme"])
        payload["confirmed"] = bool(row["confirmed"])
        payload.setdefault("updated_at", row["updated_at"])
        return payload

    def _row_to_watch_item(self, row: Any) -> dict[str, Any]:
        payload = decode_json(row["payload"], {})
        payload.setdefault("fund_code", row["fund_code"])
        payload.setdefault("fund_name", row["fund_name"])
        payload.setdefault("category", row["category"])
        payload.setdefault("reason", row["reason"])
        payload.setdefault("status", row["status"])
        payload.setdefault("notes", row["notes"] or "")
        payload.setdefault("added_at", row["added_at"])
        return payload
