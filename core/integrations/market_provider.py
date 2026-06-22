from __future__ import annotations

import json
import os
import re
from datetime import datetime
from typing import Any, Protocol

import requests


MARKET_FIELDS = (
    "fund_code",
    "fund_name",
    "latest_nav",
    "estimated_nav",
    "estimated_change",
    "daily_change",
    "return_7d",
    "return_30d",
    "return_90d",
    "return_1y",
    "update_time",
    "data_source",
    "is_real_data",
)


class MarketProvider(Protocol):
    data_source: str

    def get_fund_snapshot(self, fund_code: str) -> dict[str, Any]:
        """Return market snapshot for a fund code."""

    def get_fund_history(self, fund_code: str, days: int = 120) -> list[dict[str, Any]]:
        """Return historical NAV rows for a fund code."""

    def get_tracking_index_snapshot(
        self,
        index_code: str | None = None,
        index_name: str | None = None,
        theme: str | None = None,
    ) -> dict[str, Any]:
        """Return intraday snapshot for a tracking index."""


class MarketDataError(RuntimeError):
    pass


def normalize_fund_code(fund_code: str) -> str:
    code = re.sub(r"\D", "", str(fund_code or ""))
    if len(code) != 6:
        raise MarketDataError("基金代码必须是6位数字")
    return code


def standard_market_response(
    *,
    ok: bool,
    fund_code: str,
    fund_name: str | None = None,
    latest_nav: float | None = None,
    estimated_nav: float | None = None,
    estimated_change: float | None = None,
    daily_change: float | None = None,
    return_7d: float | None = None,
    return_30d: float | None = None,
    return_90d: float | None = None,
    return_1y: float | None = None,
    update_time: str | None = None,
    data_source: str = "none",
    is_real_data: bool = False,
    message: str = "",
) -> dict[str, Any]:
    data = {
        "ok": bool(ok),
        "fund_code": fund_code,
        "fund_name": fund_name,
        "latest_nav": latest_nav,
        "estimated_nav": estimated_nav,
        "estimated_change": estimated_change,
        "daily_change": daily_change,
        "return_7d": return_7d,
        "return_30d": return_30d,
        "return_90d": return_90d,
        "return_1y": return_1y,
        "update_time": update_time,
        "data_source": data_source,
        "is_real_data": bool(is_real_data),
        "missing_fields": [],
        "message": message,
    }
    data["missing_fields"] = [
        key
        for key in (
            "fund_name",
            "latest_nav",
            "estimated_nav",
            "estimated_change",
            "daily_change",
            "return_7d",
            "return_30d",
            "return_90d",
            "return_1y",
            "update_time",
        )
        if data.get(key) is None
    ]
    return data


def standard_tracking_index_response(
    *,
    ok: bool,
    index_name: str | None = None,
    index_code: str | None = None,
    latest: float | None = None,
    change_pct: float | None = None,
    update_time: str | None = None,
    data_source: str = "none",
    is_real_data: bool = False,
    message: str = "",
) -> dict[str, Any]:
    return {
        "ok": bool(ok),
        "index_name": index_name,
        "index_code": index_code,
        "latest": latest,
        "change_pct": change_pct,
        "update_time": update_time,
        "data_source": data_source,
        "is_real_data": bool(is_real_data),
        "message": message,
    }


class EastmoneyProvider:
    data_source = "eastmoney"

    def __init__(self, *, timeout: float = 4.0):
        self.timeout = timeout

    def get_fund_snapshot(self, fund_code: str) -> dict[str, Any]:
        code = normalize_fund_code(fund_code)
        estimate = self._fetch_estimate(code)
        performance = self._fetch_performance(code)
        merged = {**performance, **estimate}
        if not (merged.get("fund_name") or merged.get("latest_nav") or merged.get("estimated_nav")):
            raise MarketDataError("Eastmoney 未返回可用基金数据")
        return standard_market_response(
            ok=True,
            fund_code=code,
            fund_name=merged.get("fund_name"),
            latest_nav=_to_float(merged.get("latest_nav")),
            estimated_nav=_to_float(merged.get("estimated_nav")),
            estimated_change=_to_float(merged.get("estimated_change")),
            daily_change=_to_float(merged.get("daily_change")),
            return_7d=_to_float(merged.get("return_7d")),
            return_30d=_to_float(merged.get("return_30d")),
            return_90d=_to_float(merged.get("return_90d")),
            return_1y=_to_float(merged.get("return_1y")),
            update_time=merged.get("update_time"),
            data_source=self.data_source,
            is_real_data=True,
        )

    def get_fund_history(self, fund_code: str, days: int = 120) -> list[dict[str, Any]]:
        code = normalize_fund_code(fund_code)
        text = self._fetch_performance_text(code)
        history = _parse_net_worth_trend(text)
        if days and len(history) > days:
            return history[-days:]
        return history

    def get_tracking_index_snapshot(
        self,
        index_code: str | None = None,
        index_name: str | None = None,
        theme: str | None = None,
    ) -> dict[str, Any]:
        secid = _eastmoney_secid(index_code)
        if not secid:
            return standard_tracking_index_response(
                ok=False,
                index_name=index_name,
                index_code=index_code,
                data_source=self.data_source,
                is_real_data=False,
                message="暂无实时数据",
            )
        try:
            url = "https://push2.eastmoney.com/api/qt/stock/get"
            response = requests.get(
                url,
                params={"secid": secid, "fields": "f43,f57,f58,f86,f169,f170"},
                timeout=self.timeout,
                headers={"Referer": "https://quote.eastmoney.com/", "User-Agent": _ua()},
            )
            response.raise_for_status()
            payload = response.json().get("data") or {}
            latest = _eastmoney_scaled_number(payload.get("f43"))
            change_pct = _eastmoney_scaled_number(payload.get("f170"))
            if latest is None or change_pct is None:
                raise MarketDataError("Eastmoney 未返回可用指数数据")
            update_time = _format_timestamp(payload.get("f86"))
            return standard_tracking_index_response(
                ok=True,
                index_name=str(payload.get("f58") or index_name or ""),
                index_code=str(payload.get("f57") or index_code or ""),
                latest=latest,
                change_pct=change_pct,
                update_time=update_time,
                data_source=self.data_source,
                is_real_data=True,
            )
        except Exception:
            return standard_tracking_index_response(
                ok=False,
                index_name=index_name,
                index_code=index_code,
                data_source=self.data_source,
                is_real_data=False,
                message="跟踪指数实时数据获取失败",
            )

    def _fetch_estimate(self, code: str) -> dict[str, Any]:
        url = f"https://fundgz.1234567.com.cn/js/{code}.js"
        response = requests.get(
            url,
            timeout=self.timeout,
            headers={"Referer": "https://fund.eastmoney.com/", "User-Agent": _ua()},
        )
        response.raise_for_status()
        match = re.search(r"jsonpgz\((.*)\);?", response.text.strip())
        if not match:
            return {}
        payload = json.loads(match.group(1))
        return {
            "fund_name": payload.get("name"),
            "latest_nav": payload.get("dwjz"),
            "estimated_nav": payload.get("gsz"),
            "estimated_change": payload.get("gszzl"),
            "daily_change": payload.get("gszzl"),
            "update_time": payload.get("gztime"),
        }

    def _fetch_performance(self, code: str) -> dict[str, Any]:
        text = self._fetch_performance_text(code)
        result: dict[str, Any] = {}
        name = _match_js_string(text, "fS_name")
        if name:
            result["fund_name"] = name
        latest_nav = _match_first(text, (r"Data_netWorthTrend\s*=\s*\[\{[^{}]*?y:([0-9.]+)",))
        if latest_nav is not None:
            result["latest_nav"] = latest_nav
        result["return_7d"] = _match_js_number(text, "syl_1z")
        result["return_30d"] = _match_js_number(text, "syl_1y")
        result["return_90d"] = _match_js_number(text, "syl_3y")
        result["return_1y"] = _match_js_number(text, "syl_1n")
        update_stamp = _match_first(text, (r"x:([0-9]{13}),\s*y:[0-9.]+",))
        if update_stamp:
            try:
                result["update_time"] = datetime.fromtimestamp(int(update_stamp) / 1000).strftime("%Y-%m-%d")
            except (TypeError, ValueError, OSError):
                pass
        return result

    def _fetch_performance_text(self, code: str) -> str:
        url = f"https://fund.eastmoney.com/pingzhongdata/{code}.js"
        response = requests.get(
            url,
            timeout=self.timeout,
            headers={"Referer": f"https://fund.eastmoney.com/{code}.html", "User-Agent": _ua()},
        )
        response.raise_for_status()
        return response.text


class AkshareProvider:
    data_source = "akshare"

    def get_fund_snapshot(self, fund_code: str) -> dict[str, Any]:
        code = normalize_fund_code(fund_code)
        try:
            import akshare as ak  # type: ignore
        except Exception as exc:  # pragma: no cover - optional dependency
            raise MarketDataError("AKShare 未安装") from exc

        try:  # pragma: no cover - depends on optional network package
            nav_df = ak.fund_open_fund_info_em(symbol=code, indicator="单位净值走势")
            fund_name = None
            latest_nav = None
            update_time = None
            if nav_df is not None and not nav_df.empty:
                row = nav_df.iloc[-1].to_dict()
                latest_nav = _first_present(row, ("单位净值", "净值", "y"))
                update_time = str(_first_present(row, ("净值日期", "日期", "x")) or "")
            return standard_market_response(
                ok=True,
                fund_code=code,
                fund_name=fund_name,
                latest_nav=_to_float(latest_nav),
                update_time=update_time or None,
                data_source=self.data_source,
                is_real_data=True,
            )
        except Exception as exc:
            raise MarketDataError("AKShare 获取基金数据失败") from exc

    def get_fund_history(self, fund_code: str, days: int = 120) -> list[dict[str, Any]]:
        code = normalize_fund_code(fund_code)
        try:
            import akshare as ak  # type: ignore
        except Exception as exc:  # pragma: no cover - optional dependency
            raise MarketDataError("AKShare 未安装") from exc

        try:  # pragma: no cover - depends on optional network package
            nav_df = ak.fund_open_fund_info_em(symbol=code, indicator="单位净值走势")
            if nav_df is None or nav_df.empty:
                return []
            rows: list[dict[str, Any]] = []
            for _, row in nav_df.tail(days).iterrows():
                data = row.to_dict()
                rows.append(
                    {
                        "date": str(_first_present(data, ("净值日期", "日期", "x")) or ""),
                        "nav": _to_float(_first_present(data, ("单位净值", "净值", "y"))),
                        "change_pct": _to_float(_first_present(data, ("日增长率", "涨跌幅", "equityReturn"))),
                    }
                )
            return [row for row in rows if row["date"] and row["nav"] is not None]
        except Exception as exc:
            raise MarketDataError("AKShare 获取历史净值失败") from exc

    def get_tracking_index_snapshot(
        self,
        index_code: str | None = None,
        index_name: str | None = None,
        theme: str | None = None,
    ) -> dict[str, Any]:
        return standard_tracking_index_response(
            ok=False,
            index_name=index_name,
            index_code=index_code,
            data_source=self.data_source,
            is_real_data=False,
            message="AKShare 指数实时接口暂未启用",
        )


class MockProvider:
    data_source = "mock"

    def get_fund_snapshot(self, fund_code: str) -> dict[str, Any]:
        code = normalize_fund_code(fund_code)
        return standard_market_response(
            ok=True,
            fund_code=code,
            fund_name=f"模拟基金 {code}",
            latest_nav=None,
            estimated_nav=None,
            estimated_change=None,
            daily_change=None,
            return_7d=None,
            return_30d=None,
            return_90d=None,
            return_1y=None,
            update_time=None,
            data_source=self.data_source,
            is_real_data=False,
            message="模拟数据，仅供测试；未获取到真实行情。",
        )

    def get_fund_history(self, fund_code: str, days: int = 120) -> list[dict[str, Any]]:
        normalize_fund_code(fund_code)
        return []

    def get_tracking_index_snapshot(
        self,
        index_code: str | None = None,
        index_name: str | None = None,
        theme: str | None = None,
    ) -> dict[str, Any]:
        return standard_tracking_index_response(
            ok=False,
            index_name=index_name,
            index_code=index_code,
            data_source=self.data_source,
            is_real_data=False,
            message="暂无实时数据",
        )


class CompositeMarketProvider:
    def __init__(self, providers: list[MarketProvider] | None = None, *, allow_mock: bool | None = None):
        self.providers = providers or [EastmoneyProvider(), AkshareProvider()]
        if allow_mock is None:
            allow_mock = os.getenv("FUNDPILOT_MARKET_ALLOW_MOCK", "true").lower() != "false"
        self.allow_mock = allow_mock

    def get_fund_snapshot(self, fund_code: str) -> dict[str, Any]:
        code = normalize_fund_code(fund_code)
        errors: list[str] = []
        for provider in self.providers:
            try:
                data = provider.get_fund_snapshot(code)
                if data.get("ok") and data.get("is_real_data"):
                    return data
                errors.append(f"{provider.data_source}: 无真实数据")
            except Exception as exc:
                errors.append(f"{getattr(provider, 'data_source', provider.__class__.__name__)}: {exc}")
        if self.allow_mock:
            data = MockProvider().get_fund_snapshot(code)
            data["message"] = "基金数据获取失败，已回退模拟结构；请稍后重试或手动录入。"
            data["errors"] = errors
            return data
        return standard_market_response(
            ok=False,
            fund_code=code,
            data_source="none",
            is_real_data=False,
            message="基金数据获取失败，请稍后重试或手动录入",
        ) | {"errors": errors}

    def get_fund_history(self, fund_code: str, days: int = 120) -> list[dict[str, Any]]:
        code = normalize_fund_code(fund_code)
        errors: list[str] = []
        for provider in self.providers:
            history_getter = getattr(provider, "get_fund_history", None)
            if not history_getter:
                continue
            try:
                rows = history_getter(code, days=days)
                real_rows = [row for row in rows if row.get("nav") is not None]
                if real_rows:
                    return real_rows[-days:] if days else real_rows
                errors.append(f"{provider.data_source}: 无历史净值")
            except Exception as exc:
                errors.append(f"{getattr(provider, 'data_source', provider.__class__.__name__)}: {exc}")
        if self.allow_mock:
            return MockProvider().get_fund_history(code, days=days)
        raise MarketDataError("历史数据不足，需手动补充")

    def get_tracking_index_snapshot(
        self,
        index_code: str | None = None,
        index_name: str | None = None,
        theme: str | None = None,
    ) -> dict[str, Any]:
        errors: list[str] = []
        for provider in self.providers:
            tracking_getter = getattr(provider, "get_tracking_index_snapshot", None)
            if not tracking_getter:
                continue
            try:
                data = tracking_getter(index_code=index_code, index_name=index_name, theme=theme)
                if data.get("ok") and data.get("is_real_data") and data.get("change_pct") is not None:
                    return data
                errors.append(f"{provider.data_source}: {data.get('message') or '无真实数据'}")
            except Exception as exc:
                errors.append(f"{getattr(provider, 'data_source', provider.__class__.__name__)}: {exc}")
        fallback = MockProvider().get_tracking_index_snapshot(index_code=index_code, index_name=index_name, theme=theme)
        fallback["data_source"] = "none" if not self.allow_mock else "mock"
        fallback["message"] = "暂无实时数据"
        fallback["errors"] = errors
        return fallback


class DisabledMarketProvider:
    data_source = "disabled"

    def get_fund_snapshot(self, fund_code: str) -> dict[str, Any]:  # pragma: no cover - defensive runtime path
        raise RuntimeError("Market API interface is disabled.")

    def get_fund_history(self, fund_code: str, days: int = 120) -> list[dict[str, Any]]:  # pragma: no cover
        raise RuntimeError("Market API interface is disabled.")

    def get_tracking_index_snapshot(
        self,
        index_code: str | None = None,
        index_name: str | None = None,
        theme: str | None = None,
    ) -> dict[str, Any]:  # pragma: no cover
        raise RuntimeError("Market API interface is disabled.")


def get_market_provider() -> CompositeMarketProvider:
    return CompositeMarketProvider()


def _ua() -> str:
    return "Mozilla/5.0 FundPilot/3.0"


def _to_float(value: Any) -> float | None:
    if value in {None, "", "--", "暂无"}:
        return None
    try:
        return float(str(value).replace("%", "").replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _match_js_string(text: str, name: str) -> str | None:
    match = re.search(rf"var\s+{re.escape(name)}\s*=\s*['\"]([^'\"]*)['\"]", text)
    return match.group(1) if match else None


def _match_js_number(text: str, name: str) -> float | None:
    raw = _match_first(text, (rf"var\s+{re.escape(name)}\s*=\s*['\"]?(-?[0-9.]+)",))
    return _to_float(raw)


def _match_first(text: str, patterns: tuple[str, ...]) -> str | None:
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1)
    return None


def _first_present(row: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        if key in row and row[key] not in {None, ""}:
            return row[key]
    return None


def _eastmoney_secid(index_code: str | None) -> str | None:
    code = str(index_code or "").strip()
    if not code:
        return None
    if re.fullmatch(r"[01]\.[A-Za-z0-9.]+", code):
        return code
    lower = code.lower()
    if lower.startswith("sh") and len(code) > 2:
        return f"1.{code[2:]}"
    if lower.startswith("sz") and len(code) > 2:
        return f"0.{code[2:]}"
    digits = re.sub(r"\D", "", code)
    if len(digits) == 6:
        if digits.startswith(("000", "880", "881", "882")):
            return f"1.{digits}"
        if digits.startswith(("399", "159")):
            return f"0.{digits}"
    return None


def _eastmoney_scaled_number(value: Any) -> float | None:
    number = _to_float(value)
    if number is None:
        return None
    return round(number / 100, 4)


def _format_timestamp(value: Any) -> str | None:
    raw = str(value or "").strip()
    if not raw or raw in {"0", "--"}:
        return None
    try:
        if len(raw) == 14:
            return datetime.strptime(raw, "%Y%m%d%H%M%S").strftime("%Y-%m-%d %H:%M")
        if len(raw) == 8:
            return datetime.strptime(raw, "%Y%m%d").strftime("%Y-%m-%d")
    except ValueError:
        return None
    return None


def _parse_net_worth_trend(text: str) -> list[dict[str, Any]]:
    match = re.search(r"Data_netWorthTrend\s*=\s*(\[[\s\S]*?\]);", text)
    if not match:
        return []
    rows: list[dict[str, Any]] = []
    for item in re.finditer(r"\{([^{}]+)\}", match.group(1)):
        raw = item.group(1)
        x = _match_first(raw, (r"x\s*:\s*([0-9]{13})",))
        y = _match_first(raw, (r"y\s*:\s*(-?[0-9.]+)",))
        change = _match_first(raw, (r"equityReturn\s*:\s*(-?[0-9.]+)",))
        if not x or y is None:
            continue
        try:
            date = datetime.fromtimestamp(int(x) / 1000).strftime("%Y-%m-%d")
        except (TypeError, ValueError, OSError):
            continue
        nav = _to_float(y)
        if nav is None:
            continue
        rows.append({"date": date, "nav": nav, "change_pct": _to_float(change)})
    return rows
