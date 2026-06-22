from __future__ import annotations

from typing import Any

import pandas as pd


NO_HISTORY_MESSAGE = "暂无历史净值数据。后续接入行情或手动记录后可生成趋势图。"


def fund_history_frame(fund_code: str, daily_records: list[dict[str, Any]]) -> pd.DataFrame | None:
    rows: list[dict[str, Any]] = []
    for record in daily_records:
        for fund in record.get("snapshot_funds", []):
            if fund.get("fund_code") != fund_code:
                continue
            rows.append(
                {
                    "date": record.get("date"),
                    "profit_rate": fund.get("profit_rate", 0.0),
                    "profit": fund.get("profit", 0.0),
                }
            )
    if not rows:
        return None
    return pd.DataFrame(rows).sort_values("date")


def has_history_data(fund_code: str, daily_records: list[dict[str, Any]]) -> bool:
    frame = fund_history_frame(fund_code, daily_records)
    return frame is not None and not frame.empty
