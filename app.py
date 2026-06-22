from __future__ import annotations

import os
from datetime import datetime
from types import SimpleNamespace
from typing import Any

import pandas as pd
import streamlit as st

from core.api.client import FundPilotAPIClient
from core.state.state_manager import get_state_manager
from fund_trend.auth_store import (
    AUTH_SESSION_PATH,
    clear_auth_session,
    load_auth_session,
    save_auth_session,
)
from fund_trend.dashboard import EMPTY_DASHBOARD_MESSAGE, build_dashboard_summary
from fund_trend.daily_return_store import (
    build_record_from_fund_pool,
    summarize_daily_returns,
    to_chart_frame,
    upsert_daily_return,
)
from fund_trend.fund_store import (
    ANALYSIS_FIELDS,
    DATA_INSUFFICIENT_MESSAGE,
    DATA_FIELDS,
    apply_pending_selected_code,
    apply_pending_confirm_form_reset,
    apply_analysis,
    clear_analysis,
    clear_stale_runtime_state,
    delete_current_runtime_state,
    display_value,
    form_seed_value,
    has_analysis_data,
    make_default_pool,
    merge_fund,
    parse_optional_float,
    parse_optional_int,
    reset_current_runtime_state,
    reset_default_runtime_state,
    reset_form_state,
    schedule_confirm_form_reset,
)
from fund_trend.form_state import (
    PRIVATE_FORM_FIELDS,
    apply_public_market_prefill_to_state,
    clear_private_form_fields_for_code_change,
    public_market_prefill,
)
from fund_trend.portfolio_analysis import INSUFFICIENT_PORTFOLIO_MESSAGE, diagnose_portfolio
from fund_trend.presentation import SCRIPT_EXPLANATION, build_risk_warnings, build_script_cards
from fund_trend.profile_store import build_profile_card, is_profile_complete
from fund_trend.recommendation_engine import recommend_directions
from fund_trend.screenshot import ScreenshotAnalysis, analyze_screenshot
from fund_trend.trend_data import NO_HISTORY_MESSAGE, fund_history_frame
from fund_trend.user_memory_store import (
    DEFAULT_USER_MEMORY,
    remember_fund_input,
)
from fund_trend.watchlist_store import (
    add_watch_item,
    convert_watch_to_holding,
    remove_watch_item,
    update_watch_notes,
)


DISCLAIMER = "当前为 Beta 内测版本，数据主要来自用户录入与截图识别。所有分析仅供辅助参考，不构成投资建议。"
APP_SUBTITLE = "AI 不替你做决定，但帮你看清组合、记录收益、发现机会"
FUND_POOL_SCHEMA_VERSION = 3
EMPTY_POOL_MESSAGE = "你还没有添加基金。请上传截图识别，或手动添加第一只基金。"
external_news_api = None
market_data_provider = None
FIELD_HELP = {
    "nav": "基金每一份的价格",
    "daily_return": "今天相对前一个交易日的涨跌比例",
    "period_return": "对应时间区间内基金净值变化",
    "latest_high": "近期观察区间内最高净值",
    "latest_low": "近期观察区间内最低净值",
    "theme_heat": "你主观判断当前赛道热度，0低100高",
    "holding_return": "当前收益 / 投入金额",
    "risk_score": "越高代表短期波动或回撤风险越大",
    "trend_score": "越高代表上涨结构越强",
    "ma_deviation": "当前价格相对于20日均线的偏离程度，用于判断是否过热或超跌",
    "short_height": "当前价格在近20日区间中的位置，0%为最低点，100%为最高点",
    "pullback_to_support": "价格是否回到历史支撑位附近",
}


def is_unedited_example_pool(pool: Any) -> bool:
    if not isinstance(pool, list):
        return False
    default_pool = make_default_pool()
    default_codes = [fund["code"] for fund in default_pool]
    if [fund.get("code") for fund in pool] != default_codes:
        return False
    editable_fields = DATA_FIELDS | ANALYSIS_FIELDS
    return all(not any(field in fund for field in editable_fields) for fund in pool)


def auth_session_storage_path() -> Any:
    return st.session_state.get("auth_session_path_override", AUTH_SESSION_PATH)


def current_username() -> str:
    auth_user = st.session_state.get("auth_user") or {}
    return str(auth_user.get("username") or "").strip()


def current_user_id() -> int | None:
    auth_user = st.session_state.get("auth_user") or {}
    user_id = auth_user.get("user_id")
    try:
        return int(user_id)
    except (TypeError, ValueError):
        return None


def is_logged_in() -> bool:
    auth_user = st.session_state.get("auth_user") or {}
    return bool(auth_user.get("logged_in") and auth_user.get("username"))


def auth_mode() -> str:
    return os.getenv("FUNDPILOT_AUTH_MODE", "mock").strip().lower() or "mock"


def database_path() -> Any:
    return st.session_state.get("db_path_override")


def api_client() -> FundPilotAPIClient:
    legacy_paths = {
        "fund_pool": st.session_state.get("fund_pool_path_override"),
        "user_memory": st.session_state.get("user_memory_path_override"),
        "profile": st.session_state.get("profile_path_override"),
        "watchlist": st.session_state.get("watchlist_path_override"),
        "daily_returns": st.session_state.get("daily_returns_path_override"),
    }
    prefer_local = bool(database_path() or any(legacy_paths.values()))
    return FundPilotAPIClient(
        db_path=database_path(),
        legacy_paths=legacy_paths,
        prefer_local=prefer_local,
    )


def storage_user_id() -> int:
    return current_user_id() or int(st.session_state.get("local_test_user_id", 1))


st.set_page_config(page_title="基金投研仪表盘", page_icon="📈", layout="wide")


def theme_css_variables() -> str:
    themes = {
        "light": {
            "background": "#f5f7fb",
            "card-background": "#ffffff",
            "text-primary": "#111827",
            "text-secondary": "#5b6472",
            "border": "#d8dee9",
            "input-background": "#ffffff",
            "button-background": "#2563eb",
            "button-text": "#ffffff",
            "danger": "#dc2626",
            "danger-bg": "rgba(220, 38, 38, 0.12)",
            "danger-border": "#dc2626",
            "warning": "#d97706",
            "warning-bg-soft": "rgba(217, 119, 6, 0.13)",
            "warning-border-soft": "#d97706",
            "success": "#059669",
            "success-bg": "rgba(5, 150, 105, 0.12)",
            "success-border": "#059669",
            "shadow": "rgba(15, 23, 42, 0.16)",
            "color-scheme": "light",
            "bg": "#f5f7fb",
            "surface": "#ffffff",
            "surface-soft": "#f8fafc",
            "text": "#111827",
            "muted": "#5b6472",
            "warning-bg": "#fff7ed",
            "warning-text": "#7c2d12",
            "warning-border": "#fdba74",
            "good": "#0f766e",
            "bad": "#b91c1c",
            "pending": "#b45309",
            "button-primary": "#2563eb",
            "button-secondary": "rgba(37, 99, 235, 0.12)",
            "button-secondary-hover": "rgba(37, 99, 235, 0.2)",
        },
        "dark": {
            "background": "#0f172a",
            "card-background": "#172033",
            "text-primary": "#e5e7eb",
            "text-secondary": "#a8b1c3",
            "border": "#334155",
            "input-background": "#172033",
            "button-background": "#3b82f6",
            "button-text": "#ffffff",
            "danger": "#f87171",
            "danger-bg": "rgba(248, 113, 113, 0.16)",
            "danger-border": "#f87171",
            "warning": "#f59e0b",
            "warning-bg-soft": "rgba(245, 158, 11, 0.15)",
            "warning-border-soft": "#f59e0b",
            "success": "#34d399",
            "success-bg": "rgba(52, 211, 153, 0.14)",
            "success-border": "#34d399",
            "shadow": "rgba(0, 0, 0, 0.28)",
            "color-scheme": "dark",
            "bg": "#0f172a",
            "surface": "#172033",
            "surface-soft": "#111827",
            "text": "#e5e7eb",
            "muted": "#a8b1c3",
            "warning-bg": "#3a2718",
            "warning-text": "#fed7aa",
            "warning-border": "#f59e0b",
            "good": "#5eead4",
            "bad": "#fca5a5",
            "pending": "#fbbf24",
            "button-primary": "#3b82f6",
            "button-secondary": "rgba(59, 130, 246, 0.16)",
            "button-secondary-hover": "rgba(59, 130, 246, 0.28)",
        },
    }
    theme = themes.get(st.session_state.get("theme_mode", "light"), themes["light"])
    return "\n".join(f"            --dash-{key}: {value};" for key, value in theme.items())


def inject_styles() -> None:
    st.markdown(
        "<style>\n"
        + f"""
        :root {{
{theme_css_variables()}
        }}
        """
        + """
        html {
            color-scheme: var(--dash-color-scheme);
        }
        #MainMenu,
        footer,
        [data-testid="stDeployButton"],
        [data-testid="stMainMenu"],
        [data-testid="stToolbar"],
        [data-testid="stDecoration"] {
            display: none !important;
        }
        body,
        .stApp {
            background: var(--dash-background);
            color: var(--dash-text-primary);
            overflow-x: hidden;
        }
        [data-testid="stAppViewContainer"],
        [data-testid="stMain"],
        [data-testid="stHeader"],
        [data-testid="stStatusWidget"] {
            background: var(--dash-background);
            color: var(--dash-text-primary);
        }
        .block-container {
            padding-top: 1.2rem;
            padding-bottom: 2rem;
            max-width: 1500px;
            overflow-x: hidden;
        }
        h1, h2, h3, h4, h5, h6, p, label {
            color: var(--dash-text-primary);
        }
        [data-testid="stMarkdownContainer"],
        [data-testid="stMarkdownContainer"] p,
        [data-testid="stCaptionContainer"],
        .stMarkdown,
        .stCaption {
            color: var(--dash-text-primary);
        }
        .dashboard-card {
            background: var(--dash-card-background);
            border: 1px solid var(--dash-border);
            border-radius: 8px;
            padding: 16px;
            margin-bottom: 14px;
            color: var(--dash-text-primary);
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.06);
        }
        .fund-list-item {
            border: 1px solid var(--dash-border);
            background: var(--dash-card-background);
            border-radius: 8px;
            padding: 12px;
            margin-bottom: 10px;
            color: var(--dash-text-primary);
        }
        .fund-code, .muted, .card-title {
            color: var(--dash-text-secondary);
            font-size: 0.9rem;
        }
        .score-value {
            font-size: 2rem;
            font-weight: 750;
            line-height: 1.1;
            color: var(--dash-text-primary);
        }
        .pending {
            color: var(--dash-pending);
            font-weight: 650;
        }
        .disclaimer {
            background: var(--dash-warning-bg);
            color: var(--dash-warning-text);
            border: 1px solid var(--dash-warning-border);
            border-radius: 8px;
            padding: 10px 12px;
            margin-bottom: 14px;
            font-weight: 650;
        }
        .badge {
            display: inline-block;
            padding: 3px 8px;
            border-radius: 999px;
            border: 1px solid var(--dash-border);
            background: var(--dash-surface-soft);
            color: var(--dash-text-primary);
            font-size: 0.78rem;
            margin-right: 5px;
            margin-bottom: 6px;
        }
        .badge-good { color: var(--dash-good); }
        .badge-bad { color: var(--dash-bad); }
        .tracking-up {
            color: var(--dash-danger);
            font-weight: 760;
        }
        .tracking-down {
            color: var(--dash-success);
            font-weight: 760;
        }
        .tracking-neutral {
            color: var(--dash-text-secondary);
            font-weight: 650;
        }
        .script-box {
            background: var(--dash-card-background);
            border: 1px solid var(--dash-border);
            border-radius: 8px;
            padding: 14px;
            min-height: 128px;
            color: var(--dash-text-primary);
        }
        .risk-box {
            border: 1px solid var(--dash-success-border);
            border-left-width: 4px;
            background: var(--dash-success-bg);
            color: var(--dash-text-primary);
            padding: 10px 12px;
            border-radius: 6px;
            margin-bottom: 8px;
        }
        .risk-high {
            border-color: var(--dash-danger-border);
            background: var(--dash-danger-bg);
        }
        .risk-high .score-value { color: var(--dash-danger); }
        .risk-box.risk-high { border-color: var(--dash-danger-border); background: var(--dash-danger-bg); }
        .risk-mid {
            border-color: var(--dash-warning-border-soft);
            background: var(--dash-warning-bg-soft);
        }
        .risk-mid .score-value { color: var(--dash-warning); }
        .risk-box.risk-mid { border-color: var(--dash-warning-border-soft); background: var(--dash-warning-bg-soft); }
        .risk-low {
            border-color: var(--dash-success-border);
            background: var(--dash-success-bg);
        }
        .risk-low .score-value { color: var(--dash-success); }
        .risk-box.risk-low { border-color: var(--dash-success-border); background: var(--dash-success-bg); }
        .sticky-panel {
            position: sticky;
            top: 0.8rem;
        }
        div.stButton > button {
            background: var(--dash-button-secondary);
            color: var(--dash-text-primary);
            border: 1px solid var(--dash-border);
            border-radius: 9px;
            cursor: pointer;
            transition: transform 140ms ease, filter 140ms ease, box-shadow 140ms ease, background 140ms ease;
        }
        div.stButton > button:hover {
            transform: scale(1.02);
            filter: brightness(1.03);
            background: var(--dash-button-secondary-hover);
            box-shadow: 0 8px 18px var(--dash-shadow);
            border-color: var(--dash-button-primary);
            cursor: pointer;
        }
        div.stButton > button[kind="primary"],
        button[kind="primary"] {
            background: var(--dash-button-background);
            color: var(--dash-button-text);
            border-color: var(--dash-button-background);
        }
        div.stButton > button[kind="primary"]:hover,
        button[kind="primary"]:hover {
            background: var(--dash-button-primary);
            color: var(--dash-button-text);
        }
        div[role="radiogroup"] label {
            background: var(--dash-button-secondary);
            border: 1px solid var(--dash-border);
            border-radius: 8px;
            padding: 0.45rem 0.75rem;
            margin-right: 0.35rem;
            cursor: pointer;
            transition: transform 140ms ease, box-shadow 140ms ease, background 140ms ease;
        }
        div[role="radiogroup"] label:hover {
            transform: scale(1.02);
            background: var(--dash-button-secondary-hover);
            box-shadow: 0 8px 18px rgba(15, 23, 42, 0.12);
        }
        @supports ((backdrop-filter: blur(8px)) or (-webkit-backdrop-filter: blur(8px))) {
            .dashboard-card, .fund-list-item, .script-box {
                background: color-mix(in srgb, var(--dash-card-background) 78%, transparent);
                -webkit-backdrop-filter: blur(8px);
                backdrop-filter: blur(8px);
            }
        }
        div[data-testid="stNumberInput"] input,
        div[data-testid="stTextInput"] input,
        div[data-testid="stDateInput"] input,
        div[data-testid="stSelectbox"] div,
        div[data-testid="stTextArea"] textarea {
            color: var(--dash-text-primary);
            -webkit-text-fill-color: var(--dash-text-primary);
            background: var(--dash-input-background);
            border-color: var(--dash-border);
        }
        input::placeholder,
        textarea::placeholder {
            color: var(--dash-text-secondary) !important;
            opacity: 1;
        }
        div[data-testid="stFileUploader"] section,
        div[data-testid="stFileUploader"] button,
        div[data-testid="stDataFrame"],
        div[data-testid="stMetric"],
        div[data-baseweb="select"] > div {
            background: var(--dash-card-background);
            color: var(--dash-text-primary);
            border-color: var(--dash-border);
        }
        div[data-testid="stFileUploader"] button {
            background: var(--dash-button-secondary);
            border: 1px solid var(--dash-border);
            border-radius: 9px;
            transition: transform 140ms ease, box-shadow 140ms ease, background 140ms ease;
        }
        div[data-testid="stFileUploader"] button:hover {
            transform: scale(1.02);
            background: var(--dash-button-secondary-hover);
            box-shadow: 0 8px 18px var(--dash-shadow);
        }
        div[data-testid="stMetric"] label,
        div[data-testid="stMetric"] div,
        div[data-testid="stFileUploader"] * {
            color: var(--dash-text-primary);
        }
        img,
        canvas,
        iframe,
        .stPlotlyChart,
        .stDataFrame {
            max-width: 100%;
        }
        div[data-testid="column"] {
            min-width: 0;
        }
        div[data-testid="stHorizontalBlock"] {
            gap: 1rem;
        }
        @media (max-width: 900px) {
            .score-value { font-size: 1.65rem; }
            .dashboard-card { padding: 13px; }
            .block-container {
                padding-left: 0.75rem;
                padding-right: 0.75rem;
                max-width: 100%;
            }
            div[data-testid="stHorizontalBlock"] {
                flex-wrap: wrap;
            }
            div[data-testid="column"] {
                flex: 1 1 100% !important;
                width: 100% !important;
                min-width: 100% !important;
            }
            div.stButton > button {
                width: 100%;
            }
            div[role="radiogroup"] {
                display: flex;
                flex-wrap: wrap;
                gap: 0.35rem;
            }
            div[role="radiogroup"] label {
                margin-right: 0;
                flex: 1 1 auto;
            }
            div[data-testid="stNumberInput"],
            div[data-testid="stTextInput"],
            div[data-testid="stSelectbox"],
            div[data-testid="stTextArea"],
            div[data-testid="stDateInput"] {
                width: 100%;
            }
            .sticky-panel {
                position: static;
            }
            .fund-list-item,
            .dashboard-card,
            .script-box {
                overflow-wrap: anywhere;
            }
            .dashboard-card,
            .fund-list-item,
            .script-box {
                margin-bottom: 0.55rem;
            }
            div[data-testid="stDataFrame"] {
                overflow-x: auto;
            }
            div[data-testid="stForm"] {
                overflow-x: hidden;
            }
        }
        @media (max-width: 520px) {
            h1 { font-size: 1.8rem; }
            h2, h3 { font-size: 1.25rem; }
            .score-value { font-size: 1.35rem; }
            .badge { font-size: 0.72rem; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def initialize_state() -> None:
    auth_session = load_auth_session(auth_session_storage_path())
    restored_auth = None
    if auth_session.get("session_token"):
        profile_response = api_client().restore_profile(auth_session.get("session_token"))
        profile = profile_response.get("profile") if profile_response.get("ok") else None
        if profile:
            restored_auth = {
                "logged_in": True,
                "user_id": profile.get("user_id"),
                "username": profile.get("username"),
                "display_name": profile.get("display_name"),
                "session_token": auth_session.get("session_token"),
            }
    if restored_auth:
        auth_session = restored_auth
    st.session_state.setdefault("auth_user", auth_session)
    st.session_state.setdefault("auth_loaded_username", current_username())
    if is_logged_in() and st.session_state.get("auth_loaded_username") != current_username():
        st.session_state.auth_loaded_username = current_username()
        for key in {
            "fund_pool",
            "user_profile",
            "watchlist",
            "daily_returns",
            "user_memory",
            "selected_code",
            "pending_selected_code",
        }:
            st.session_state.pop(key, None)

    client = api_client()
    user_id = storage_user_id()
    persisted_pool = client.list_funds(user_id)
    persisted_profile = client.load_profile(user_id)
    persisted_watchlist = client.list_watchlist(user_id)
    persisted_daily_returns = client.list_daily_returns(user_id)
    persisted_memory = client.load_user_memory(user_id) or DEFAULT_USER_MEMORY
    if st.session_state.get("fund_pool_schema_version") != FUND_POOL_SCHEMA_VERSION:
        existing_pool = st.session_state.get("fund_pool")
        if existing_pool:
            st.session_state.fund_pool = existing_pool
            st.session_state.pending_selected_code = st.session_state.get("selected_code")
        elif persisted_pool:
            st.session_state.fund_pool = persisted_pool
            st.session_state.pending_selected_code = persisted_pool[0].get("code")
        else:
            st.session_state.fund_pool = []
            st.session_state.pending_selected_code = None
        st.session_state.screenshot_analysis = None
        st.session_state.form_version = 0
        st.session_state.edit_mode = True
        st.session_state.fund_pool_schema_version = FUND_POOL_SCHEMA_VERSION
    st.session_state.setdefault("fund_pool", persisted_pool)
    apply_pending_selected_code(st.session_state)
    if "selected_code" not in st.session_state:
        st.session_state.selected_code = st.session_state.fund_pool[0]["code"] if st.session_state.fund_pool else None
    else:
        codes = {fund.get("code") for fund in st.session_state.fund_pool}
        if st.session_state.selected_code not in codes:
            st.session_state.selected_code = st.session_state.fund_pool[0]["code"] if st.session_state.fund_pool else None
    st.session_state.setdefault("screenshot_analysis", None)
    st.session_state.setdefault("form_version", 0)
    st.session_state.setdefault("edit_mode", True)
    st.session_state.setdefault("user_profile", persisted_profile)
    st.session_state.setdefault("watchlist", persisted_watchlist)
    st.session_state.setdefault("daily_returns", persisted_daily_returns)
    st.session_state.setdefault("user_memory", persisted_memory)
    st.session_state.setdefault("pending_funds", [])
    st.session_state.setdefault("theme_mode", "light")
    st.session_state.setdefault("prediction_mode", "balanced")
    st.session_state.setdefault("confirm_form_blank_mode", False)
    st.session_state.setdefault("show_profile_form", not is_profile_complete(st.session_state.user_profile))
    st.session_state.setdefault("analysis_state", {"ready": False, "visible": False})
    st.session_state.setdefault("welcome_toast", None)
    st.session_state.setdefault("market_pulse", None)
    st.session_state.setdefault("tracking_snapshots_by_code", {})
    st.session_state.setdefault("market_pulse_signature", None)
    apply_pending_confirm_form_reset(st.session_state)


def handle_selected_code_change() -> None:
    st.session_state.confirm_form_blank_mode = False
    clear_stale_runtime_state(st.session_state)
    reset_form_state(st.session_state, clear_ocr=True, clear_analysis_state=True, increment_version=True)


def selected_fund() -> dict[str, Any] | None:
    for fund in st.session_state.fund_pool:
        if fund["code"] == st.session_state.selected_code:
            return fund
    return None


def render_value(value: Any, *, suffix: str = "", decimals: int = 2, thousands: bool = False) -> str:
    rendered = display_value(value, suffix=suffix, decimals=decimals, thousands=thousands)
    if rendered == "待确认":
        return '<span class="pending">待确认</span>'
    return rendered


def input_seed(fund: dict[str, Any], extracted: dict[str, str], label: str, field: str) -> str:
    if st.session_state.get("confirm_form_blank_mode"):
        return ""
    blank_fields = st.session_state.get("confirm_blank_fields", set())
    if "*" in blank_fields or field in blank_fields:
        return ""
    prefill = st.session_state.get("market_prefill") or {}
    prefill_code = str(prefill.get("code") or "").strip()
    fund_code = str((fund or {}).get("code") or "").strip()
    if field in PRIVATE_FORM_FIELDS and prefill_code and prefill_code != fund_code:
        return ""
    if prefill.get(field) not in {None, ""}:
        return str(prefill[field])
    return form_seed_value(fund, {}, "", field)


def enrich_prefill_with_trend_structure(code: str, prefill: dict[str, Any]) -> dict[str, Any]:
    if not code:
        return prefill
    response = fetch_market_history(code, days=120)
    structure = response.get("structure") or {}
    if structure.get("ok"):
        derived = structure.get("derived_fields") or {}
        prefill = dict(prefill)
        prefill.update({key: value for key, value in derived.items() if value not in {None, ""}})
        prefill["trend_structure_source"] = "real_history"
        prefill["history_points"] = structure.get("history_points")
    else:
        prefill = dict(prefill)
        prefill["trend_structure_source"] = "insufficient_history"
        prefill["trend_structure_message"] = structure.get("message") or response.get("message") or "历史数据不足，需手动补充"
    return prefill


def should_allow_main_without_login() -> bool:
    test_override_keys = {
        "fund_pool_path_override",
        "user_memory_path_override",
        "profile_path_override",
        "watchlist_path_override",
        "daily_returns_path_override",
    }
    return any(st.session_state.get(key) for key in test_override_keys)


def login_panel() -> None:
    mode = auth_mode()
    submitted = False
    registered = False
    username = ""
    password = ""
    st.markdown(
        f"""
        <div class="dashboard-card">
            <div class="card-title">{"用户登录" if mode == "real" else "本地用户登录"}</div>
            <div>登录后，基金池、关注列表、用户记忆和收益记录会绑定到当前 user_id。</div>
            <div class="muted">当前认证模式：{mode}。本地默认 mock，云端建议 FUNDPILOT_AUTH_MODE=real。</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if mode == "real":
        tabs = st.tabs(["登录", "注册"])
        with tabs[0]:
            with st.form("real_login_form"):
                username = st.text_input("用户名或邮箱", placeholder="例如 drunk 或 drunk@example.com")
                password = st.text_input("密码", type="password")
                submitted = st.form_submit_button("登录", type="primary", width="stretch")
        with tabs[1]:
            with st.form("real_register_form"):
                reg_username = st.text_input("注册用户名")
                reg_email = st.text_input("邮箱")
                reg_password = st.text_input("设置密码", type="password")
                reg_confirm = st.text_input("确认密码", type="password")
                registered = st.form_submit_button("注册并登录", type="primary", width="stretch")
        if registered:
            try:
                auth_response = api_client().register(reg_username, reg_email, reg_password, reg_confirm)
                if not auth_response.get("ok", True):
                    st.warning(auth_response.get("message") or "注册失败")
                    return
                complete_login(auth_response)
            except Exception as exc:
                st.warning(str(exc))
            return
    else:
        st.markdown(
            """
            <div class="dashboard-card">
                <div class="card-title">真实多用户模式已准备</div>
                <div class="muted">当前本地默认使用 mock 登录。云端设置 FUNDPILOT_AUTH_MODE=real 后，将启用用户名/邮箱/密码登录和注册。</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        with st.form("local_login_form"):
            username = st.text_input("用户名", placeholder="例如 drunk")
            password = ""
            submitted = st.form_submit_button("登录", type="primary", width="stretch")
    if submitted:
        try:
            auth_response = api_client().login_with_password(username, password) if mode == "real" else api_client().login(username)
            if not auth_response.get("ok", True):
                st.warning(auth_response.get("message") or "登录失败")
                return
            complete_login(auth_response)
        except ValueError as exc:
            st.warning(str(exc))


def complete_login(auth_response: dict[str, Any]) -> None:
    st.session_state.auth_user = {
        "logged_in": True,
        "user_id": auth_response["user_id"],
        "username": auth_response["username"],
        "display_name": auth_response.get("display_name") or auth_response["username"],
        "session_token": auth_response["token"],
    }
    save_auth_session(auth_response["username"], auth_session_storage_path())
    session_file = load_auth_session(auth_session_storage_path())
    session_file["session_token"] = st.session_state.auth_user["session_token"]
    session_file["user_id"] = st.session_state.auth_user["user_id"]
    from fund_trend.json_store import save_json

    save_json(auth_session_storage_path(), session_file)
    st.session_state.auth_loaded_username = st.session_state.auth_user["username"]
    st.session_state.welcome_toast = f"欢迎回来，{st.session_state.auth_user['display_name']}"
    for key in [
        "fund_pool",
        "user_profile",
        "watchlist",
        "daily_returns",
        "user_memory",
        "selected_code",
        "pending_selected_code",
        "fund_pool_schema_version",
    ]:
        st.session_state.pop(key, None)
    st.rerun()


def user_status_panel() -> None:
    auth_user = st.session_state.get("auth_user") or {}
    if not is_logged_in():
        return
    cols = st.columns([3, 1])
    with cols[0]:
        st.caption(f"当前用户：{auth_user.get('display_name') or auth_user.get('username')} ｜ 本地数据目录：data/users/{auth_user.get('username')}")
    with cols[1]:
        if st.button("退出登录", width="stretch"):
            api_client().logout(auth_user.get("session_token"))
            st.session_state.auth_user = clear_auth_session(auth_session_storage_path())
            for key in [
                "fund_pool",
                "user_profile",
                "watchlist",
                "daily_returns",
                "user_memory",
                "selected_code",
                "pending_selected_code",
                "analysis_state",
                "screenshot_analysis",
                "fund_pool_schema_version",
            ]:
                st.session_state.pop(key, None)
            st.rerun()


def render_welcome_toast() -> None:
    message = st.session_state.pop("welcome_toast", None)
    if not message:
        return
    st.markdown(
        f"""
        <div class="welcome-toast">{message}</div>
        <style>
        .welcome-toast {{
            position: fixed;
            top: 18px;
            right: 22px;
            z-index: 9999;
            padding: 12px 16px;
            border-radius: 12px;
            border: 1px solid var(--dash-border);
            background: color-mix(in srgb, var(--dash-card-background) 82%, transparent);
            color: var(--dash-text-primary);
            box-shadow: 0 12px 26px var(--dash-shadow);
            -webkit-backdrop-filter: blur(12px);
            backdrop-filter: blur(12px);
            animation: fundpilotToast 2s ease forwards;
            pointer-events: none;
        }}
        @keyframes fundpilotToast {{
            0% {{ opacity: 0; transform: translateY(-8px) scale(0.98); }}
            15% {{ opacity: 1; transform: translateY(0) scale(1); }}
            80% {{ opacity: 1; transform: translateY(0) scale(1); }}
            100% {{ opacity: 0; transform: translateY(-8px) scale(0.98); }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_scroll_to_result() -> None:
    target = st.session_state.pop("scroll_target", None)
    if target != "analysis-result":
        return
    st.markdown(
        """
        <script>
        setTimeout(() => {
          const anchor = window.parent.document.getElementById("analysis-result-anchor");
          if (anchor) anchor.scrollIntoView({behavior: "smooth", block: "start"});
        }, 250);
        </script>
        """,
        unsafe_allow_html=True,
    )


def option_index(options: list[str], selected: str) -> int:
    try:
        return options.index(selected)
    except ValueError:
        return 0


def persist_fund_pool() -> None:
    st.session_state.fund_pool = api_client().replace_funds(storage_user_id(), st.session_state.fund_pool)


def persist_watchlist() -> None:
    st.session_state.watchlist = api_client().replace_watchlist(storage_user_id(), st.session_state.watchlist)


def persist_daily_returns() -> None:
    st.session_state.daily_returns = api_client().replace_daily_returns(storage_user_id(), st.session_state.daily_returns)


def persist_user_memory() -> None:
    st.session_state.user_memory = api_client().save_user_memory(storage_user_id(), st.session_state.user_memory)


def mark_watchlist_refreshed() -> None:
    st.session_state.watchlist_refresh_version = int(st.session_state.get("watchlist_refresh_version", 0)) + 1


def risk_color_class(score: int | float | None) -> str:
    if score is None:
        return "risk-low"
    if score >= 80:
        return "risk-high"
    if score >= 50:
        return "risk-mid"
    return "risk-low"


def analysis_risk_class(analysis: Any | None) -> str:
    return risk_color_class(analysis.risk_score if analysis else 80)


def normalize_action_text(action: str | None) -> str:
    if not action:
        return "待确认"
    return str(action).replace("不追建议高", "建议不追高").replace("不建议追高", "建议不追高")


def _namespace(data: Any) -> Any:
    if isinstance(data, dict):
        return SimpleNamespace(**data)
    return data


def calculate_analysis_if_ready(fund: dict[str, Any] | None) -> Any | None:
    if fund is None:
        return None
    analysis_fund = fund_with_tracking_sentiment(fund) or fund
    analysis = api_client().analyze_trend(analysis_fund)
    return _namespace(analysis) if analysis else None


def prediction_for(fund: dict[str, Any], analysis: Any) -> Any:
    analysis_fund = fund_with_tracking_sentiment(fund) or fund
    response = api_client().analyze_mode(analysis_fund, mode=st.session_state.get("prediction_mode", "balanced"))
    prediction = response.get("prediction") or {}
    return _namespace(prediction)


def market_prefill_from_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": snapshot.get("fund_name"),
        "code": snapshot.get("fund_code"),
        "nav": snapshot.get("latest_nav") or snapshot.get("estimated_nav"),
        "daily_return": snapshot.get("daily_change") or snapshot.get("estimated_change"),
        "return_1m": snapshot.get("return_30d"),
        "return_3m": snapshot.get("return_90d"),
        "return_1y": snapshot.get("return_1y"),
        "latest_nav": snapshot.get("latest_nav"),
        "estimated_nav": snapshot.get("estimated_nav"),
        "estimated_change": snapshot.get("estimated_change"),
        "daily_change": snapshot.get("daily_change"),
        "return_7d": snapshot.get("return_7d"),
        "return_30d": snapshot.get("return_30d"),
        "return_90d": snapshot.get("return_90d"),
        "update_time": snapshot.get("update_time"),
        "data_source": snapshot.get("data_source"),
        "is_real_data": snapshot.get("is_real_data"),
    }


def render_market_source(snapshot: dict[str, Any] | None) -> None:
    if not snapshot:
        return
    source = snapshot.get("data_source") or "none"
    if snapshot.get("is_real_data"):
        st.success(f"数据来源：{source.capitalize()} ｜ 更新时间：{snapshot.get('update_time') or '暂无'}")
    elif snapshot.get("ok"):
        st.info("模拟数据，仅供测试；未获取到真实行情。")
    else:
        st.warning(snapshot.get("message") or "基金数据获取失败，请稍后重试或手动录入")


def fetch_market_snapshot(code: str) -> dict[str, Any]:
    client = api_client()
    if hasattr(client, "market_fund"):
        return client.market_fund(code)
    if hasattr(client, "fetch_market_fund"):
        return client.fetch_market_fund(code)
    from core.integrations.market_provider import MarketDataError, get_market_provider, standard_market_response

    try:
        return get_market_provider().get_fund_snapshot(code)
    except MarketDataError:
        return standard_market_response(
            ok=False,
            fund_code=str(code or ""),
            data_source="none",
            is_real_data=False,
            message="基金数据获取失败，请稍后重试或手动录入",
        )


def fetch_market_history(code: str, days: int = 120) -> dict[str, Any]:
    client = api_client()
    if hasattr(client, "market_fund_history"):
        try:
            return client.market_fund_history(code, days=days)
        except Exception:
            pass

    from core.integrations.market_provider import MarketDataError, get_market_provider
    from core.services.analytics_service import AnalyticsService

    try:
        history = get_market_provider().get_fund_history(code, days=days)
    except (MarketDataError, Exception):
        history = []
    structure = AnalyticsService().derive_trend_structure(history)
    return {
        "ok": bool(history),
        "fund_code": code,
        "days": days,
        "history": history,
        "data_source": "eastmoney" if history else "none",
        "is_real_data": bool(history),
        "structure": structure,
        "message": "" if history else "历史净值数据获取失败",
    }


def fund_pool_signature(funds: list[dict[str, Any]]) -> tuple[tuple[str, str], ...]:
    return tuple(
        sorted(
            (
                str(fund.get("code") or fund.get("fund_code") or ""),
                str(fund.get("holding_amount") or fund.get("position") or ""),
            )
            for fund in funds
            if isinstance(fund, dict)
        )
    )


def fetch_market_pulse(*, force: bool = False) -> dict[str, Any] | None:
    funds = st.session_state.get("fund_pool", [])
    signature = fund_pool_signature(funds)
    if not force and st.session_state.get("market_pulse") is not None and st.session_state.get("market_pulse_signature") == signature:
        return st.session_state.market_pulse
    try:
        pulse = api_client().market_tracking_portfolio(storage_user_id(), funds=funds)
    except Exception:
        pulse = {
            "ok": False,
            "snapshots": [],
            "included_items": [],
            "missing_items": [],
            "portfolio_estimated_change_pct": None,
            "portfolio_estimated_profit": None,
            "up_count": 0,
            "down_count": 0,
            "update_time": "",
            "message": "跟踪指数实时数据获取失败",
        }
    snapshots = {
        str(item.get("fund_code") or ""): item
        for item in pulse.get("snapshots", [])
        if isinstance(item, dict) and item.get("fund_code")
    }
    st.session_state.market_pulse = pulse
    st.session_state.tracking_snapshots_by_code = snapshots
    st.session_state.market_pulse_signature = signature
    return pulse


def tracking_snapshot_for_fund(fund: dict[str, Any] | None) -> dict[str, Any]:
    if not fund:
        return {}
    code = str(fund.get("code") or fund.get("fund_code") or "")
    return st.session_state.get("tracking_snapshots_by_code", {}).get(code) or {}


def fund_with_tracking_sentiment(fund: dict[str, Any] | None) -> dict[str, Any] | None:
    if fund is None:
        return None
    enriched = dict(fund)
    tracking = tracking_snapshot_for_fund(fund)
    change_pct = parse_optional_float(tracking.get("change_pct"))
    if tracking.get("is_real_data") and change_pct is not None:
        enriched["tracking_index_name"] = tracking.get("tracking_index_name")
        enriched["tracking_index_code"] = tracking.get("tracking_index_code")
        enriched["tracking_index_change_pct"] = change_pct
        enriched["tracking_index_update_time"] = tracking.get("update_time")
        enriched["tracking_index_data_source"] = tracking.get("data_source")
        enriched["tracking_index_is_real_data"] = True
    return enriched


def enrich_prefill_with_tracking(code: str, prefill: dict[str, Any]) -> dict[str, Any]:
    try:
        snapshot = api_client().market_tracking(code, prefill.get("name"))
    except Exception:
        return prefill
    st.session_state.tracking_snapshots_by_code = {
        **st.session_state.get("tracking_snapshots_by_code", {}),
        str(snapshot.get("fund_code") or code): snapshot,
    }
    if snapshot.get("is_real_data") and snapshot.get("change_pct") is not None:
        prefill["tracking_index_name"] = snapshot.get("tracking_index_name")
        prefill["tracking_index_code"] = snapshot.get("tracking_index_code")
        prefill["tracking_index_change_pct"] = snapshot.get("change_pct")
        prefill["tracking_index_update_time"] = snapshot.get("update_time")
        prefill["tracking_index_data_source"] = snapshot.get("data_source")
        prefill["tracking_index_is_real_data"] = True
    return prefill


def format_signed_pct(value: Any) -> str:
    number = parse_optional_float(value)
    if number is None:
        return "暂无实时数据"
    sign = "+" if number > 0 else ""
    return f"{sign}{number:.2f}%"


def format_signed_money(value: Any) -> str:
    number = parse_optional_float(value)
    if number is None:
        return "暂无"
    sign = "+" if number > 0 else ""
    return f"{sign}{number:.2f} 元"


def tracking_change_class(value: Any) -> str:
    number = parse_optional_float(value)
    if number is None:
        return "tracking-neutral"
    if number > 0:
        return "tracking-up"
    if number < 0:
        return "tracking-down"
    return "tracking-neutral"


def render_data_source_label(source: Any, *, is_real_data: bool = False) -> str:
    text = str(source or "none")
    label_map = {
        "eastmoney": "Eastmoney",
        "akshare": "AKShare",
        "mock": "mock",
        "manual_mapping": "manual",
        "none": "none",
    }
    label = label_map.get(text, text)
    suffix = "实时" if is_real_data else "参考"
    return f'<span class="badge">{label}｜{suffix}</span>'


def analysis_fields(analysis: Any) -> dict[str, Any]:
    return {
        "trend_score": analysis.trend_score,
        "risk_score": analysis.risk_score,
        "risk_level": analysis.risk_level,
        "up_probability": analysis.up_probability,
        "sideways_probability": analysis.sideways_probability,
        "down_probability": analysis.down_probability,
        "action": analysis.action,
        "updated_at": analysis.updated_at,
    }


def prepare_pending_fund(imported: dict[str, Any], screenshot_analysis: ScreenshotAnalysis | None, form_values: dict[str, Any]) -> dict[str, Any]:
    pending = dict(imported)
    if form_values.get("use_chart_structure") and screenshot_analysis and screenshot_analysis.is_fund_screenshot:
        pending["created_new_high"] = bool(pending["created_new_high"] or screenshot_analysis.created_new_high)
        pending["high_pullback"] = bool(pending["high_pullback"] or screenshot_analysis.high_pullback)
        nav_value = parse_optional_float(pending.get("nav"))
        if nav_value is not None:
            if screenshot_analysis.higher_high and pending["latest_high"] is None:
                pending["latest_high"] = nav_value * 1.08
                pending["previous_high"] = nav_value * 1.03
            if screenshot_analysis.higher_low and pending["latest_low"] is None:
                pending["latest_low"] = nav_value * 0.98
                pending["previous_low"] = nav_value * 0.95
    pending["confirmed"] = True
    return pending


def add_pending_fund(pending: dict[str, Any]) -> tuple[bool, str]:
    code = str(pending.get("code") or "").strip()
    if not code:
        return False, "请填写基金代码或从OCR选择"
    if any(str(item.get("code") or "").strip() == code for item in st.session_state.pending_funds):
        return False, "该基金已存在于队列中"
    st.session_state.pending_funds.append(pending)
    return True, "已加入待提交队列"


def commit_pending_funds() -> None:
    if not st.session_state.pending_funds:
        st.warning("待提交队列为空。")
        return

    imported_code: str | None = None
    imported_fund: dict[str, Any] | None = None
    has_analysis = False
    for pending in list(st.session_state.pending_funds):
        st.session_state.fund_pool, imported_code = merge_fund(st.session_state.fund_pool, pending)
        imported_fund = next(item for item in st.session_state.fund_pool if item["code"] == imported_code)
        analysis = calculate_analysis_if_ready(imported_fund)
        if analysis is None:
            st.session_state.fund_pool = clear_analysis(st.session_state.fund_pool, imported_code)
        else:
            st.session_state.fund_pool = apply_analysis(st.session_state.fund_pool, imported_code, analysis_fields(analysis))
            has_analysis = True

    persist_fund_pool()
    st.session_state.pending_funds = []
    if imported_code and imported_fund:
        st.session_state.analysis_state = {
            "ready": True,
            "visible": True,
            "code": imported_code,
            "has_analysis": has_analysis,
        }
        st.session_state.scroll_target = "analysis-result"
        st.session_state.welcome_toast = "已生成分析结果"
        st.session_state.user_memory = remember_fund_input(st.session_state.user_memory, imported_fund)
        persist_user_memory()
        st.session_state.pending_selected_code = imported_code
    st.session_state.notice = "已提交队列并更新基金池。"


def pending_queue_panel() -> None:
    st.markdown("#### 待提交队列")
    pending_funds = st.session_state.get("pending_funds", [])
    if not pending_funds:
        st.info("暂无待提交基金。确认导入后会先进入这里，支持连续录入。")
        return

    for idx, item in enumerate(pending_funds):
        cols = st.columns([3, 1])
        with cols[0]:
            st.markdown(
                f"""
                <div class="fund-list-item">
                    <b>{item.get("name") or "待确认"}</b>
                    <div class="fund-code">{item.get("code") or "代码待确认"}</div>
                    <div class="muted">当前净值 {display_value(item.get("nav"), decimals=4)} ｜ 持仓金额 {display_value(item.get("holding_amount"), suffix=" 元", decimals=2, thousands=True)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with cols[1]:
            if st.button("删除", key=f"delete_pending_{idx}", width="stretch"):
                st.session_state.pending_funds.pop(idx)
                st.rerun()

    action_cols = st.columns(2)
    with action_cols[0]:
        if st.button("提交全部", type="primary", width="stretch"):
            commit_pending_funds()
            st.session_state.confirm_form_blank_mode = True
            st.session_state.force_blank_confirm_form = True
            schedule_confirm_form_reset(st.session_state, fields={"*"}, clear_ocr=True, focus=True)
            st.rerun()
    with action_cols[1]:
        if st.button("清空队列", width="stretch"):
            st.session_state.pending_funds = []
            st.rerun()


def investment_profile_panel() -> None:
    st.markdown("### 投资画像")
    profile = st.session_state.user_profile
    if st.session_state.get("show_profile_form", True):
        with st.form("profile_form"):
            col1, col2, col3 = st.columns(3)
            with col1:
                amount_range = st.selectbox(
                    "投资金额区间",
                    ["1000以下", "1000-10000", "10000以上"],
                    index=_choice_index(["1000以下", "1000-10000", "10000以上"], profile.get("amount_range")),
                )
                max_drawdown = st.selectbox(
                    "可接受最大回撤",
                    ["5%", "15%", "30%"],
                    index=_choice_index(["5%", "15%", "30%"], profile.get("max_drawdown")),
                )
            with col2:
                horizon = st.selectbox(
                    "投资周期",
                    ["短线：1个月内", "中线：3-12个月", "长线：1年以上"],
                    index=_choice_index(["短线：1个月内", "中线：3-12个月", "长线：1年以上"], profile.get("horizon")),
                )
                risk_preference = st.selectbox(
                    "风险偏好",
                    ["稳健", "平衡", "激进"],
                    index=_choice_index(["稳健", "平衡", "激进"], profile.get("risk_preference")),
                )
            with col3:
                auto_invest = st.selectbox(
                    "是否定投",
                    ["是", "否", "还没决定"],
                    index=_choice_index(["是", "否", "还没决定"], profile.get("auto_invest")),
                )
                preferred_tracks = st.multiselect(
                    "偏好赛道",
                    ["AI", "半导体", "算力", "红利", "医疗", "港股科技", "美股科技", "宽基指数", "债券"],
                    default=profile.get("preferred_tracks") or [],
                )
            submitted = st.form_submit_button("保存投资画像", type="primary", width="stretch")
        if submitted:
            profile_payload = {
                "amount_range": amount_range,
                "horizon": horizon,
                "max_drawdown": max_drawdown,
                "risk_preference": risk_preference,
                "preferred_tracks": preferred_tracks,
                "auto_invest": auto_invest,
            }
            profile_payload["profile_card"] = build_profile_card(profile_payload)
            st.session_state.user_profile = api_client().save_profile(storage_user_id(), profile_payload)
            st.session_state.show_profile_form = False
            st.success("已保存投资画像。")
            st.rerun()
        return

    card = profile.get("profile_card") or build_profile_card(profile)
    st.markdown(
        f"""
        <div class="dashboard-card">
            <div class="card-title">画像卡片</div>
            <span class="badge">风险等级 {card.get("risk_level", "待确认")}</span>
            <span class="badge">投资类型 {card.get("investment_type", "待确认")}</span>
            <span class="badge">是否定投 {profile.get("auto_invest", "待确认")}</span>
            <div><b>适合的组合方向：</b>{card.get("portfolio_direction", "待确认")}</div>
            <div class="muted">偏好赛道：{"、".join(profile.get("preferred_tracks") or ["待确认"])}</div>
            <div class="muted">注意事项：{"；".join(card.get("notes", []))}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("重新填写画像"):
        st.session_state.show_profile_form = True
        st.rerun()


def _choice_index(options: list[str], value: Any) -> int:
    try:
        return options.index(str(value))
    except ValueError:
        return 0


def dashboard_panel(diagnosis: dict[str, Any]) -> None:
    st.markdown("### 首页概览")
    summary = build_dashboard_summary(
        st.session_state.fund_pool,
        st.session_state.watchlist,
        st.session_state.daily_returns,
        diagnosis,
    )
    if not summary["has_data"]:
        st.info(EMPTY_DASHBOARD_MESSAGE)

    metric_cols = st.columns(4)
    metric_cols[0].metric("今日收益", display_value(summary["today_profit"], decimals=2))
    metric_cols[1].metric("累计收益", f"{summary['cumulative_profit']:.2f}")
    metric_cols[2].metric("最近 7 天收益", f"{summary['recent_7_profit']:.2f}")
    metric_cols[3].metric("连续盈利 / 亏损", f"{summary['profit_streak']} / {summary['loss_streak']} 天")

    metric_cols2 = st.columns(4)
    metric_cols2[0].metric("当前持仓基金数量", summary["holding_count"])
    metric_cols2[1].metric("关注基金数量", summary["watch_count"])
    metric_cols2[2].metric("组合评分", display_value(summary["portfolio_score"], decimals=0))
    metric_cols2[3].metric("风险等级", summary["risk_level"])

    st.markdown(
        f"""
        <div class="dashboard-card">
            <div class="card-title">AI 一句话总结</div>
            <div>{summary["ai_summary"]}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def market_pulse_panel() -> None:
    pulse = fetch_market_pulse(force=False)
    if pulse is None:
        return
    change = pulse.get("portfolio_estimated_change_pct")
    profit = pulse.get("portfolio_estimated_profit")
    change_class = tracking_change_class(change)
    update_time = pulse.get("update_time") or "暂无"
    missing_count = len(pulse.get("missing_items") or [])
    included_count = len(pulse.get("included_items") or [])
    st.markdown("### 市场脉搏")
    pulse_cols = st.columns([1.2, 1, 1, 1, 1])
    pulse_cols[0].markdown(
        f"""
        <div class="dashboard-card">
            <div class="card-title">组合实时估算</div>
            <div class="score-value {change_class}">{format_signed_pct(change)}</div>
            <div class="muted">≈ {format_signed_money(profit)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    pulse_cols[1].metric("上涨", pulse.get("up_count", 0))
    pulse_cols[2].metric("下跌", pulse.get("down_count", 0))
    pulse_cols[3].metric("纳入估算", included_count)
    pulse_cols[4].metric("暂无实时数据", missing_count)
    st.info("跟踪指数为盘中参考，不等于基金最终净值。")
    st.caption(f"更新时间：{update_time}")
    if st.button("刷新市场脉搏", type="primary", width="stretch"):
        fetch_market_pulse(force=True)
        st.toast("已刷新市场脉搏")
        st.rerun()


def fund_pool_panel() -> None:
    st.markdown("### 我的基金池")

    options = [fund["code"] for fund in st.session_state.fund_pool]
    if len(options) > 1:
        st.radio(
            "基金列表",
            options,
            format_func=lambda code: next(
                f"{fund['name']}｜{fund['code']}" for fund in st.session_state.fund_pool if fund["code"] == code
            ),
            key="selected_code",
            on_change=handle_selected_code_change,
            label_visibility="collapsed",
        )
    elif len(options) == 1:
        if st.session_state.get("selected_code") != options[0]:
            st.session_state.selected_code = options[0]
        only_fund = st.session_state.fund_pool[0]
        st.markdown(
            f"""
            <div class="dashboard-card">
                <div class="card-title">当前基金</div>
                <b>{only_fund.get("name", "待确认")}｜{only_fund.get("code", "待确认")}</b>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.info(EMPTY_POOL_MESSAGE)

    if st.button("编辑持仓", width="stretch"):
        st.session_state.edit_mode = True
        st.session_state.confirm_form_blank_mode = False
        st.session_state.form_version += 1
        st.rerun()

    for fund in st.session_state.fund_pool:
        example_badge = '<span class="badge">示例数据</span>' if fund.get("is_example") else ""
        tracking = st.session_state.get("tracking_snapshots_by_code", {}).get(str(fund.get("code") or "")) or {}
        tracking_name = tracking.get("tracking_index_name") or "暂无跟踪指数"
        tracking_change = tracking.get("change_pct")
        tracking_update = tracking.get("update_time") or "暂无"
        tracking_source = render_data_source_label(
            tracking.get("data_source") or "none",
            is_real_data=bool(tracking.get("is_real_data")),
        )
        tracking_line = (
            f'<div class="muted">跟踪指数：{tracking_name} {tracking_source}</div>'
            f'<div class="muted">实时涨跌：<span class="{tracking_change_class(tracking_change)}">{format_signed_pct(tracking_change)}</span> ｜ 更新时间：{tracking_update}</div>'
        )
        st.markdown(
            f"""
            <div class="fund-list-item">
                <b>{fund.get("name", "待确认")}</b> {example_badge}
                <div class="fund-code">{fund.get("code", "待确认")} ｜ {fund.get("theme", "主题待确认")}</div>
                {tracking_line}
                <div class="muted">持仓金额 {render_value(fund.get("holding_amount"), suffix=" 元", decimals=2, thousands=True)}</div>
                <div class="muted">持有收益 {render_value(fund.get("holding_profit"), suffix=" 元", decimals=2, thousands=True)} ｜ 收益率 {render_value(fund.get("holding_return"), suffix="%", decimals=2)}</div>
                <div class="muted">当前净值 {render_value(fund.get("nav"), decimals=4)} ｜ 趋势 {render_value(fund.get("trend_score"), decimals=0)} ｜ 风险 {render_value(fund.get("risk_score"), decimals=0)}</div>
                <div class="muted">建议 {normalize_action_text(fund.get("action")) if fund.get("action") else '<span class="pending">待确认</span>'} ｜ 更新 {fund.get("updated_at") or '<span class="pending">待确认</span>'}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("#### 重置")
    confirm_current = st.checkbox("确认清空当前基金数据", key="confirm_reset_current")
    if st.button("重置当前基金数据", width="stretch"):
        if confirm_current and st.session_state.selected_code:
            reset_current_runtime_state(st.session_state, st.session_state.selected_code)
            persist_fund_pool()
            st.rerun()
        if not st.session_state.selected_code:
            st.warning("当前没有可重置的基金。")
            return
        st.warning("请先勾选确认清空当前基金数据。")

    confirm_delete = st.checkbox("确认删除当前基金", key="confirm_delete_current")
    if st.button("删除当前基金", width="stretch"):
        if confirm_delete and st.session_state.selected_code:
            delete_current_runtime_state(st.session_state, st.session_state.selected_code)
            persist_fund_pool()
            st.rerun()
        if not st.session_state.selected_code:
            st.warning("当前没有可删除的基金。")
            return
        st.warning("请先勾选确认删除当前基金。")

    confirm_all = st.checkbox("确认载入/恢复示例基金池", key="confirm_reset_all")
    example_button_label = "载入示例基金池" if not st.session_state.fund_pool else "恢复示例基金池"
    if st.button(example_button_label, width="stretch"):
        if confirm_all:
            reset_default_runtime_state(st.session_state)
            persist_fund_pool()
            st.rerun()
        st.warning("请先勾选确认载入/恢复示例基金池。")


def memory_panel() -> None:
    st.markdown("### 用户记忆")
    st.caption("跨会话保存最近输入；基金列表统一以“我的基金池”为准。")
    memory = st.session_state.user_memory

    last_inputs = memory.get("last_inputs") or {}
    if last_inputs.get("fund_name") or last_inputs.get("fund_code"):
        st.markdown("#### 历史输入记录")
        st.markdown(
            f"""
            <div class="dashboard-card">
                <div class="card-title">最近一次输入</div>
                <b>{last_inputs.get("fund_name") or "待确认"}｜{last_inputs.get("fund_code") or "待确认"}</b>
                <div class="muted">持仓金额 {render_value(last_inputs.get("position"), suffix=" 元", decimals=2, thousands=True)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    if st.button("清除记忆", width="stretch"):
        st.session_state.user_memory = api_client().save_user_memory(storage_user_id(), DEFAULT_USER_MEMORY)
        st.success("已清除本地用户记忆。")
        st.rerun()


def compact_watchlist_panel() -> None:
    st.markdown("### 关注列表")
    status_labels = {"watching": "观察中", "held": "已转持仓", "ignored": "已忽略"}
    if not st.session_state.watchlist:
        st.info("暂无关注基金。")
        return
    for item in st.session_state.watchlist[:5]:
        st.markdown(
            f"""
            <div class="fund-list-item">
                <b>{item.get("fund_name", "待确认")}</b>
                <div class="fund-code">{item.get("fund_code", "待确认")} ｜ {item.get("category", "主题待确认")}</div>
                <div class="muted">{status_labels.get(item.get("status"), item.get("status") or "观察中")}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def screenshot_panel() -> ScreenshotAnalysis | None:
    st.markdown("#### 截图识别模式")
    uploaded_file = st.file_uploader(
        "上传蚂蚁基金/支付宝基金截图（<10MB）",
        type=["png", "jpg", "jpeg", "webp"],
        help="建议上传清晰截图（<10MB）。识别结果只会进入确认区，不会直接覆盖基金池。",
    )
    if uploaded_file is None:
        return st.session_state.screenshot_analysis

    st.image(uploaded_file, caption="截图预览", width="stretch")
    with st.spinner("正在分析截图结构..."):
        st.session_state.screenshot_analysis = analyze_screenshot(uploaded_file)

    analysis = st.session_state.screenshot_analysis
    result_class = "risk-low" if analysis.is_fund_screenshot else "risk-high"
    st.markdown(
        f"""
        <div class="dashboard-card {result_class}">
            <div class="card-title">AI 识图结果</div>
            <b>{analysis.chart_shape}</b>
            <div class="muted">置信度 {analysis.confidence}/100 ｜ {analysis.confidence_label} ｜ OCR {'可用' if analysis.ocr_available else '未启用'}</div>
            <div class="pending">自动识别结果，请人工确认后再导入。</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    for note in analysis.notes:
        st.caption(note)
    if analysis.extracted_fields:
        st.json(analysis.extracted_fields, expanded=False)
    return analysis


def ocr_pending_panel(extracted: dict[str, Any]) -> None:
    if not extracted:
        return
    rows = [
        ("基金名称", extracted.get("fund_name") or extracted.get("基金名称") or extracted.get("疑似基金名称")),
        ("基金代码", extracted.get("fund_code") or extracted.get("基金代码")),
        ("当前净值", extracted.get("nav") or extracted.get("当前净值")),
        ("日涨跌幅", extracted.get("daily_change") or extracted.get("日涨跌幅")),
        ("持仓金额", extracted.get("holding_value") or extracted.get("我的持仓金额")),
    ]
    rows = [{"字段": label, "识别结果": value or "待确认"} for label, value in rows]
    st.markdown("##### OCR待确认结构化结果")
    st.caption("识别结果只作为参考，不会直接写入输入框；请人工确认后再录入或导入。")
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def imported_analysis_panel(fund: dict[str, Any] | None, analysis: Any | None) -> None:
    state = st.session_state.get("analysis_state", {})
    if not state.get("visible"):
        return
    st.markdown('<div id="analysis-result-anchor"></div>', unsafe_allow_html=True)
    st.success("确认导入成功")
    if fund is None:
        st.info("基金已导入，但当前未找到选中基金，请在基金池中选择后查看。")
        return
    st.markdown(
        f"""
        <div class="dashboard-card">
            <div class="card-title">基金基础信息</div>
            <b>{fund.get("name", "待确认")}｜{fund.get("code", "待确认")}</b>
            <div class="muted">当前净值 {display_value(fund.get("nav"), decimals=4)} ｜ 持仓金额 {display_value(fund.get("holding_amount"), suffix=" 元", decimals=2, thousands=True)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    result_panel(fund, analysis, key_scope="imported")
    st.markdown("#### 风险提示")
    for warning in build_risk_warnings(fund, analysis):
        st.markdown(f'<div class="risk-box {analysis_risk_class(analysis)}">{warning["text"]}</div>', unsafe_allow_html=True)
    st.markdown("#### 建议操作")
    st.info((normalize_action_text(analysis.action) if analysis else DATA_INSUFFICIENT_MESSAGE) or "待确认")
    st.markdown(
        """
        <script>
        const analysisAnchor = window.parent.document.getElementById("analysis-result-anchor");
        if (analysisAnchor) analysisAnchor.scrollIntoView({behavior: "smooth", block: "start"});
        </script>
        """,
        unsafe_allow_html=True,
    )


def analysis_state_fund() -> tuple[dict[str, Any] | None, Any | None]:
    state = st.session_state.get("analysis_state", {})
    code = state.get("code")
    fund = next((item for item in st.session_state.fund_pool if item.get("code") == code), None)
    if fund is None:
        fund = next((item for item in st.session_state.get("pending_funds", []) if item.get("code") == code), None)
    return fund, calculate_analysis_if_ready(fund)


def confirmation_panel(fund: dict[str, Any] | None, screenshot_analysis: ScreenshotAnalysis | None) -> None:
    extracted = screenshot_analysis.extracted_fields if screenshot_analysis and screenshot_analysis.is_fund_screenshot else {}
    blank_fields = st.session_state.get("confirm_blank_fields", set())
    force_blank_form = bool(st.session_state.pop("force_blank_confirm_form", False))
    if force_blank_form:
        st.session_state.confirm_form_blank_mode = True
    blank_mode = bool(st.session_state.get("confirm_form_blank_mode"))
    st.markdown('<div id="confirm-input-anchor"></div>', unsafe_allow_html=True)
    st.markdown("#### AI识别结果确认区")
    st.caption("当前净值、持仓金额、持有收益、持仓收益率是四个独立字段；未识别字段保持空白，导入后显示待确认。")
    if not st.session_state.fund_pool:
        st.caption("手动添加第一只基金时，只填基金名称和基金代码也可以先导入；其他字段会显示待确认。")
    ocr_pending_panel(extracted)

    selected_options = [item["code"] for item in st.session_state.fund_pool]
    fallback_fund = {
        "name": "",
        "code": "",
        "theme": None,
        "theme_heat": 50,
    }
    fund = fallback_fund if blank_mode else (fund or fallback_fund)
    prefix_code = "new" if blank_mode else (fund.get("code") or "new")
    prefix = f"confirm_{prefix_code}_{st.session_state.form_version}"
    market_snapshot = st.session_state.get("market_snapshot")

    if st.session_state.pop("focus_confirm_form", False):
        st.info("已清空输入区，可以继续录入下一只基金。")
        st.markdown(
            """
            <script>
            const anchor = window.parent.document.getElementById("confirm-input-anchor");
            if (anchor) anchor.scrollIntoView({behavior: "smooth", block: "start"});
            setTimeout(() => {
              const inputs = window.parent.document.querySelectorAll('input[type="text"]');
              if (inputs.length) inputs[0].focus();
            }, 250);
            </script>
            """,
            unsafe_allow_html=True,
        )

    if st.button("一键清空当前表单", key=f"{prefix}_clear_all"):
        st.session_state.confirm_form_blank_mode = True
        st.session_state.force_blank_confirm_form = True
        schedule_confirm_form_reset(st.session_state, fields={"*"}, clear_ocr=True, focus=True)
        st.rerun()

    clear_cols = st.columns(4)
    clear_actions = [
        ("清空名称/代码", {"name", "code"}),
        ("清空收益字段", {"holding_amount", "holding_profit", "holding_return"}),
        ("清空涨跌幅", {"daily_return", "return_1m", "return_3m", "return_1y"}),
        ("清空OCR缓存", set()),
    ]
    for idx, (label, fields) in enumerate(clear_actions):
        with clear_cols[idx]:
            if st.button(label, key=f"{prefix}_clear_{idx}"):
                if fields:
                    st.session_state.confirm_form_blank_mode = True
                    st.session_state.force_blank_confirm_form = True
                schedule_confirm_form_reset(st.session_state, fields=fields, clear_ocr=label == "清空OCR缓存", focus=True)
                st.rerun()

    st.markdown("##### 自动获取基金数据")
    auto_cols = st.columns([1.1, 1, 1])
    with auto_cols[0]:
        auto_code = st.text_input(
            "自动获取用基金代码",
            value=str(st.session_state.get(f"{prefix}_code") or fund.get("code") or ""),
            key=f"{prefix}_auto_code",
            label_visibility="collapsed",
            placeholder="输入6位基金代码",
        )
    with auto_cols[1]:
        allow_market_overwrite = st.checkbox("允许覆盖当前输入", value=False, key=f"{prefix}_allow_market_overwrite")
    with auto_cols[2]:
        if st.button("自动获取基金数据", key=f"{prefix}_fetch_market", type="primary", width="stretch"):
            clear_private_form_fields_for_code_change(st.session_state, prefix, auto_code)
            snapshot = fetch_market_snapshot(auto_code)
            st.session_state.market_snapshot = snapshot
            if snapshot.get("ok"):
                prefill = public_market_prefill(snapshot, market_prefill_from_snapshot(snapshot))
                prefill = enrich_prefill_with_trend_structure(str(prefill.get("code") or auto_code), prefill)
                prefill = enrich_prefill_with_tracking(str(prefill.get("code") or auto_code), prefill)
                apply_public_market_prefill_to_state(
                    st.session_state,
                    prefix,
                    prefill,
                    allow_overwrite=allow_market_overwrite,
                )
                st.session_state.market_prefill = prefill
                st.session_state.confirm_form_blank_mode = False
            else:
                st.session_state.market_prefill = {}
            st.rerun()
    render_market_source(market_snapshot)
    prefill_status = st.session_state.get("market_prefill") or {}
    if prefill_status.get("trend_structure_source") == "real_history":
        st.success(f"已根据 {prefill_status.get('history_points', 0)} 条真实历史净值自动补充趋势结构。")
    elif prefill_status.get("trend_structure_source") == "insufficient_history":
        st.warning(prefill_status.get("trend_structure_message") or "历史数据不足，需手动补充")

    with st.form(f"{prefix}_form"):
        if len(selected_options) > 1:
            suggested_code = st.selectbox(
                "建议选择（可选，不会锁定手动输入）",
                selected_options,
                index=option_index(selected_options, str(fund.get("code") or selected_options[0])),
                format_func=lambda code: next(
                    f"{item['name']}｜{item['code']}" for item in st.session_state.fund_pool if item["code"] == code
                ),
                key=f"{prefix}_suggested_code",
            )
            use_suggestion = st.checkbox("使用上方建议基金填入名称和代码", value=False, key=f"{prefix}_use_suggestion")
            select_code = suggested_code if use_suggestion else ""
            st.caption("自由输入模式：可以直接输入基金名称和基金代码，下拉框只作为建议。")
        elif selected_options:
            suggested_code = selected_options[0]
            use_suggestion = False
            select_code = ""
            st.caption("自由输入模式：可以直接输入基金名称和基金代码。")
        else:
            st.info("自由输入模式：当前基金池为空，请在下方输入基金名称和代码后确认导入。")
            suggested_code = ""
            use_suggestion = False
            select_code = ""
        row1 = st.columns([1.25, 0.75])
        if extracted.get("疑似基金名称") and not extracted.get("基金名称"):
            st.caption("识别到疑似基金名称，请人工确认后再导入。")
        with row1[0]:
            market_name = (st.session_state.get("market_prefill") or {}).get("name")
            name_seed = "" if ("*" in blank_fields or "name" in blank_fields) else str(market_name or fund.get("name") or "")
            name = st.text_input("基金名称", value=name_seed, key=f"{prefix}_name")
        with row1[1]:
            market_code = (st.session_state.get("market_prefill") or {}).get("code")
            code_seed = "" if ("*" in blank_fields or "code" in blank_fields) else str(select_code or market_code or fund.get("code") or "")
            code = st.text_input("基金代码", value=code_seed, key=f"{prefix}_code")

        col1, col2 = st.columns(2)
        with col1:
            nav = st.text_input("当前净值（基金单位净值）", value=input_seed(fund, extracted, "当前净值", "nav"), key=f"{prefix}_nav", help=FIELD_HELP["nav"])
            daily_return = st.text_input("今日涨跌幅 (%)", value=input_seed(fund, extracted, "日涨跌幅", "daily_return"), key=f"{prefix}_daily_return", help=FIELD_HELP["daily_return"])
            return_1m = st.text_input("近1月涨跌幅（%）", value=input_seed(fund, extracted, "近1月涨跌幅", "return_1m"), key=f"{prefix}_return_1m", help=FIELD_HELP["period_return"])
            return_3m = st.text_input("近3月涨跌幅（%）", value=input_seed(fund, extracted, "近3月涨跌幅", "return_3m"), key=f"{prefix}_return_3m", help=FIELD_HELP["period_return"])
            return_1y = st.text_input("近1年涨跌幅（%）", value=input_seed(fund, extracted, "近1年涨跌幅", "return_1y"), key=f"{prefix}_return_1y", help=FIELD_HELP["period_return"])
        with col2:
            holding_amount = st.text_input("我的持仓金额（元）", value=input_seed(fund, extracted, "我的持仓金额", "holding_amount"), key=f"{prefix}_holding_amount")
            holding_profit = st.text_input("持有收益（元）", value=input_seed(fund, extracted, "我的持仓收益", "holding_profit"), key=f"{prefix}_holding_profit")
            holding_return = st.text_input("持仓收益率（%）", value=input_seed(fund, extracted, "我的持仓收益率", "holding_return"), key=f"{prefix}_holding_return", help=FIELD_HELP["holding_return"])
            theme_heat = st.slider(
                "主题热度（0-100）",
                min_value=0,
                max_value=100,
                value=parse_optional_int(extracted.get("主题热度")) or parse_optional_int(fund.get("theme_heat")) or 50,
                step=1,
                help=FIELD_HELP["theme_heat"],
                key=f"{prefix}_theme_heat",
            )

        st.markdown("##### 趋势结构补充")
        structure_cols = st.columns(2)
        with structure_cols[0]:
            latest_high = st.text_input("最近高点净值", value=input_seed(fund, extracted, "最近高点净值", "latest_high"), key=f"{prefix}_latest_high", help=FIELD_HELP["latest_high"])
            previous_high = st.text_input("前一高点净值", value=input_seed(fund, {}, "", "previous_high"), key=f"{prefix}_previous_high")
            ma_deviation = st.text_input("均线偏移（%）", value=input_seed(fund, {}, "", "ma_deviation"), key=f"{prefix}_ma_deviation", help=FIELD_HELP["ma_deviation"])
        with structure_cols[1]:
            latest_low = st.text_input("最近低点净值", value=input_seed(fund, extracted, "最近低点净值", "latest_low"), key=f"{prefix}_latest_low", help=FIELD_HELP["latest_low"])
            previous_low = st.text_input("前一低点净值", value=input_seed(fund, {}, "", "previous_low"), key=f"{prefix}_previous_low")
            acceleration = st.text_input("短线高度 / 加速度（%）", value=input_seed(fund, {}, "", "acceleration"), key=f"{prefix}_acceleration", help=FIELD_HELP["short_height"])

        flag_cols = st.columns(4)
        detected_created_new_high = bool(screenshot_analysis.created_new_high) if screenshot_analysis and screenshot_analysis.is_fund_screenshot else bool(fund.get("created_new_high", False))
        detected_high_pullback = bool(screenshot_analysis.high_pullback) if screenshot_analysis and screenshot_analysis.is_fund_screenshot else bool(fund.get("high_pullback", False))
        with flag_cols[0]:
            pullback_to_support = st.checkbox("回踩支撑", value=bool(fund.get("pullback_to_support", False)), key=f"{prefix}_pullback", help=FIELD_HELP["pullback_to_support"])
        with flag_cols[1]:
            created_new_high = st.checkbox("是否创新高", value=detected_created_new_high, key=f"{prefix}_new_high")
        with flag_cols[2]:
            high_pullback = st.checkbox("是否高位回调", value=detected_high_pullback, key=f"{prefix}_high_pullback")
        with flag_cols[3]:
            use_chart_structure = st.checkbox("采用截图结构", value=bool(screenshot_analysis and screenshot_analysis.is_fund_screenshot), key=f"{prefix}_use_chart")

        submitted = st.form_submit_button("确认导入", type="primary", width="stretch")

    st.session_state.pop("confirm_blank_fields", None)

    if not submitted:
        return

    state_manager = get_state_manager(st.session_state)
    if not state_manager.acquire_submit_lock():
        st.warning("正在处理上一次提交，请稍等。")
        return

    form_values = {
        "name": st.session_state.get(f"{prefix}_name", name),
        "code": st.session_state.get(f"{prefix}_code", code),
        "nav": st.session_state.get(f"{prefix}_nav", nav),
        "daily_return": st.session_state.get(f"{prefix}_daily_return", daily_return),
        "return_1m": st.session_state.get(f"{prefix}_return_1m", return_1m),
        "return_3m": st.session_state.get(f"{prefix}_return_3m", return_3m),
        "return_1y": st.session_state.get(f"{prefix}_return_1y", return_1y),
        "holding_amount": st.session_state.get(f"{prefix}_holding_amount", holding_amount),
        "holding_profit": st.session_state.get(f"{prefix}_holding_profit", holding_profit),
        "holding_return": st.session_state.get(f"{prefix}_holding_return", holding_return),
        "latest_high": st.session_state.get(f"{prefix}_latest_high", latest_high),
        "previous_high": st.session_state.get(f"{prefix}_previous_high", previous_high),
        "latest_low": st.session_state.get(f"{prefix}_latest_low", latest_low),
        "previous_low": st.session_state.get(f"{prefix}_previous_low", previous_low),
        "ma_deviation": st.session_state.get(f"{prefix}_ma_deviation", ma_deviation),
        "acceleration": st.session_state.get(f"{prefix}_acceleration", acceleration),
        "theme_heat": st.session_state.get(f"{prefix}_theme_heat", theme_heat),
        "suggested_code": st.session_state.get(f"{prefix}_suggested_code", ""),
        "use_suggestion": st.session_state.get(f"{prefix}_use_suggestion", False),
        "pullback_to_support": st.session_state.get(f"{prefix}_pullback", pullback_to_support),
        "created_new_high": st.session_state.get(f"{prefix}_new_high", created_new_high),
        "high_pullback": st.session_state.get(f"{prefix}_high_pullback", high_pullback),
        "use_chart_structure": st.session_state.get(f"{prefix}_use_chart", use_chart_structure),
    }
    form_values = state_manager.snapshot_payload(form_values)
    print(
        "current_session_state",
        {
            key: value
            for key, value in form_values.items()
            if key in {"name", "code", "nav", "daily_return", "return_1m", "return_3m", "return_1y"}
        },
    )

    code_text = str(form_values["code"] or "").strip()
    session_select_code = str(form_values["suggested_code"] or "").strip() if form_values["use_suggestion"] else ""
    final_code = (code_text or session_select_code).strip()
    valid_payload, payload_message = state_manager.validate_submit_payload({"code": final_code})
    if not valid_payload:
        state_manager.release_submit_lock()
        st.warning(payload_message)
        return
    final_name = str(form_values["name"] or "").strip() or "待确认"
    imported = {
        "name": final_name,
        "code": final_code,
        "theme": fund.get("theme"),
        "theme_heat": parse_optional_int(form_values["theme_heat"]) or 50,
        "nav": parse_optional_float(form_values["nav"]),
        "daily_return": parse_optional_float(form_values["daily_return"]),
        "return_1m": parse_optional_float(form_values["return_1m"]),
        "return_3m": parse_optional_float(form_values["return_3m"]),
        "return_1y": parse_optional_float(form_values["return_1y"]),
        "holding_amount": parse_optional_float(form_values["holding_amount"]),
        "holding_profit": parse_optional_float(form_values["holding_profit"]),
        "holding_return": parse_optional_float(form_values["holding_return"]),
        "latest_high": parse_optional_float(form_values["latest_high"]),
        "previous_high": parse_optional_float(form_values["previous_high"]),
        "latest_low": parse_optional_float(form_values["latest_low"]),
        "previous_low": parse_optional_float(form_values["previous_low"]),
        "ma_deviation": parse_optional_float(form_values["ma_deviation"]),
        "acceleration": parse_optional_float(form_values["acceleration"]),
        "pullback_to_support": bool(form_values["pullback_to_support"]),
        "created_new_high": bool(form_values["created_new_high"]),
        "high_pullback": bool(form_values["high_pullback"]),
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "confirmed": True,
    }
    market_prefill = st.session_state.get("market_prefill") or {}
    for structure_field in ("pullback_to_support", "created_new_high", "high_pullback"):
        if structure_field in market_prefill:
            imported[structure_field] = bool(market_prefill[structure_field])
    for field in (
        "latest_nav",
        "estimated_nav",
        "estimated_change",
        "daily_change",
        "return_7d",
        "return_30d",
        "return_90d",
        "return_1y",
        "data_source",
        "is_real_data",
        "update_time",
        "trend_structure_source",
        "history_points",
        "short_term_height",
        "tracking_index_name",
        "tracking_index_code",
        "tracking_index_change_pct",
        "tracking_index_update_time",
        "tracking_index_data_source",
        "tracking_index_is_real_data",
    ):
        if market_prefill.get(field) not in {None, ""}:
            imported[field] = market_prefill[field]
    if imported.get("is_real_data"):
        imported["data_label"] = f"真实数据：{imported.get('data_source')}"
    elif imported.get("data_source") == "mock":
        imported["data_label"] = "模拟数据，仅供测试"

    pending = prepare_pending_fund(imported, screenshot_analysis, form_values)
    ok, message = add_pending_fund(pending)
    if not ok:
        state_manager.release_submit_lock()
        st.warning(message)
        return

    analysis = calculate_analysis_if_ready(pending)
    if analysis is None:
        st.session_state.notice = f"{message}；{DATA_INSUFFICIENT_MESSAGE}"
    else:
        pending.update(analysis_fields(analysis))
        st.session_state.notice = "已加入待提交队列，并生成临时趋势分析。"
    st.session_state.analysis_state = {
        "ready": True,
        "visible": True,
        "code": pending.get("code"),
        "pending": True,
        "has_analysis": analysis is not None,
    }
    st.session_state.scroll_target = "analysis-result"
    st.session_state.welcome_toast = "已生成分析结果"
    state_manager.reset_after_submit()
    st.session_state.pop("market_prefill", None)
    st.session_state.pop("market_snapshot", None)
    schedule_confirm_form_reset(st.session_state, fields={"*"}, clear_ocr=True, focus=False)
    st.rerun()


def result_panel(fund: dict[str, Any], analysis: Any | None, *, key_scope: str = "main") -> None:
    st.markdown('<div id="analysis-result-anchor"></div>', unsafe_allow_html=True)
    st.markdown("#### 趋势结果")
    if analysis is None:
        st.markdown(
            """
            <div class="dashboard-card">
                <div class="card-title">分析状态</div>
                <div class="score-value">待确认</div>
                <div class="pending">数据不足，需补充净值或涨跌幅后再分析。</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    prediction = prediction_for(fund, analysis)
    forecast = api_client().forecast_tplus(
        fund_code=str(fund.get("code") or ""),
        mode=st.session_state.get("prediction_mode", "balanced"),
        user_id=storage_user_id(),
        fund=fund_with_tracking_sentiment(fund) or fund,
    )
    source_label = "部分数据来自用户录入"
    if fund.get("is_real_data"):
        source_label = f"真实行情：{fund.get('data_source')}"
    elif fund.get("data_source") == "mock":
        source_label = "模拟数据，仅供测试"
    mode_cards = prediction.mode_cards or []
    view_cards = "\n".join(
        f"""
        <div class="dashboard-card {'risk-mid' if card.get('mode') == prediction.mode else ''}">
            <div class="card-title">{card.get('mode')}视角{'（当前）' if card.get('mode') == prediction.mode else ''}</div>
            <div><b>{card.get('core_judgement')}</b></div>
            <div class="score-value">{card.get('operation_tendency')}</div>
            <div class="muted">上涨 {card.get('up_probability')}% ｜ 震荡 {card.get('sideways_probability')}% ｜ 下跌 {card.get('down_probability')}%</div>
            <div class="muted">判定依据：{card.get('reason_summary')}</div>
            <div class="pending">风险提醒：{card.get('risk_reminder')}</div>
            <div class="muted">适合用户：{card.get('suitable_for')}</div>
        </div>
        """
        for card in mode_cards
    )
    consensus_html = f'<div class="dashboard-card"><div class="pending">{prediction.consensus_note}</div></div>' if prediction.consensus_note else ""
    structure_note = ""
    if fund.get("trend_structure_source") == "real_history":
        structure_note = f" ｜ 趋势结构来自 {fund.get('history_points', 0)} 条历史净值"
    elif fund.get("trend_structure_source") == "insufficient_history":
        structure_note = " ｜ 历史数据不足，需手动补充趋势结构"
    st.markdown(
        f"""
        <div class="dashboard-card">
            <div class="card-title" title="{FIELD_HELP["trend_score"]}">趋势评分 ?</div>
            <div class="score-value">{analysis.trend_score}/100</div>
            <div class="muted">{analysis.trend_state} ｜ 当前净值 {display_value(fund.get("nav"), decimals=4)}</div>
        </div>
        <div class="dashboard-card {risk_color_class(analysis.risk_score)}">
            <div class="card-title" title="{FIELD_HELP["risk_score"]}">风险评分 ?</div>
            <div class="score-value">{analysis.risk_score}/100</div>
            <div class="muted">风险等级：{analysis.risk_level}</div>
        </div>
        <div class="dashboard-card">
            <div class="card-title">预测模式：{prediction.mode}</div>
            <div class="muted">{prediction.explanation}</div>
            <div class="score-value">{prediction.action_bias}</div>
            <div class="muted">上涨 {prediction.up_probability}% ｜ 震荡 {prediction.sideways_probability}% ｜ 下跌 {prediction.down_probability}%</div>
            <div class="muted">数据来源：{source_label}{structure_note}</div>
            <div class="muted">判定依据：{prediction.reason_summary}</div>
            <div class="pending">风险提醒：{prediction.risk_reminder}</div>
            <div class="muted">原始建议：{normalize_action_text(analysis.action)}</div>
            <div class="muted">持仓金额 {display_value(fund.get("holding_amount"), suffix=" 元", decimals=2, thousands=True)} ｜ 持有收益 {display_value(fund.get("holding_profit"), suffix=" 元", decimals=2, thousands=True)} ｜ 收益率 {display_value(fund.get("holding_return"), suffix="%", decimals=2)}</div>
        </div>
        <div class="dashboard-card">
            <div class="card-title">T+1 / T+2 短期倾向</div>
            <div class="muted">T+1 上行概率 {forecast.get("next_1d_up_probability", "暂无")}% ｜ T+2 上行概率 {forecast.get("next_2d_up_probability", "暂无")}%</div>
            <div class="muted">震荡 {forecast.get("sideways_probability", "暂无")}% ｜ 下行 {forecast.get("downside_probability", "暂无")}% ｜ 置信度 {forecast.get("confidence", "low")}</div>
            <div class="muted">{forecast.get("reason_summary", "")}</div>
            <div class="pending">{forecast.get("disclaimer", "仅供辅助参考，不构成投资建议")}</div>
        </div>
        <div class="dashboard-card">
            <div class="card-title">保守 / 平衡 / 激进视角对比</div>
        </div>
        {view_cards}
        {consensus_html}
        """,
        unsafe_allow_html=True,
    )
    st.caption(f"趋势评分：{FIELD_HELP['trend_score']}。风险评分：{FIELD_HELP['risk_score']}。")
    st.markdown("##### 未来 1-3 天概率")
    st.progress(prediction.up_probability, text=f"上涨概率 {prediction.up_probability}%")
    st.progress(prediction.sideways_probability, text=f"震荡概率 {prediction.sideways_probability}%")
    st.progress(max(0, prediction.down_probability), text=f"下跌概率 {prediction.down_probability}%")
    st.caption(analysis.short_term_view)

    st.markdown("##### 结构信号")
    badges = []
    for label, enabled in analysis.structure_flags.items():
        if enabled:
            cls = "badge-good" if label in {"高点抬高", "低点抬高", "回踩支撑", "主题热度高", "创新高"} else "badge-bad"
            badges.append(f'<span class="badge {cls}">{label}</span>')
    st.markdown("".join(badges) or "暂无明显结构信号。", unsafe_allow_html=True)

    with st.expander("多因子评分明细", expanded=False):
        factor_df = pd.DataFrame([{"因子": key, "得分": value} for key, value in analysis.factor_scores.items()])
        st.dataframe(factor_df, hide_index=True, width="stretch")

    if st.button("加入关注", key=f"watch_current_{key_scope}_{fund.get('code')}", width="stretch"):
        st.session_state.watchlist = add_watch_item(
            st.session_state.watchlist,
            {
                "fund_name": fund.get("name"),
                "fund_code": fund.get("code"),
                "category": fund.get("theme") or "持仓基金",
                "reason": f"当前趋势评分 {analysis.trend_score}，适合进一步观察。",
                "status": "held",
                "notes": "从持仓分析结果加入关注。",
            },
        )
        persist_watchlist()
        mark_watchlist_refreshed()
        st.success("已加入关注基金。")
        st.rerun()

    st.markdown("##### 手动历史趋势")
    history = fund_history_frame(str(fund.get("code")), st.session_state.daily_returns)
    if history is None or history.empty:
        st.info(NO_HISTORY_MESSAGE)
    else:
        st.line_chart(history.set_index("date")[["profit_rate"]])


def right_analysis_panel(fund: dict[str, Any] | None, analysis: Any | None) -> None:
    st.markdown('<div class="sticky-panel">', unsafe_allow_html=True)
    diagnosis = diagnose_portfolio(st.session_state.fund_pool, st.session_state.user_profile)
    st.markdown("#### 组合评分")
    if diagnosis.get("status") == "ok":
        st.markdown(
            f"""
            <div class="dashboard-card {risk_color_class(100 - int(diagnosis.get("score", 0)))}">
                <div class="card-title">当前组合</div>
                <div class="score-value">{diagnosis.get("score")}/100</div>
                <div class="muted">{diagnosis.get("portfolio_type")} ｜ 风险 {diagnosis.get("risk_level")}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.info("组合评分待确认，需补充持仓金额、主题和涨跌幅。")

    if fund is None:
        st.markdown("#### 风险提示")
        st.info(EMPTY_POOL_MESSAGE)
        st.markdown(
            """
            <div class="dashboard-card">
                <div class="card-title">简要解释</div>
                <div class="muted">右侧会在你导入或选择基金后，展示趋势评分、风险评分和可参考操作。</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown("</div>", unsafe_allow_html=True)
        return

    st.markdown("#### 风险提示")
    if analysis is None:
        missing = []
        for label, field in [
            ("当前净值", "nav"),
            ("日涨跌幅", "daily_return"),
            ("近1月涨跌幅", "return_1m"),
            ("近3月涨跌幅", "return_3m"),
            ("近1年涨跌幅", "return_1y"),
        ]:
            if parse_optional_float(fund.get(field)) is None:
                missing.append(label)
        st.warning("需要补充：" + "、".join(missing or ["净值或涨跌幅"]))
    else:
        for warning in build_risk_warnings(fund, analysis):
            st.markdown(f'<div class="risk-box {analysis_risk_class(analysis)}">{warning["text"]}</div>', unsafe_allow_html=True)

    st.markdown("#### 可研究方向")
    cards = recommend_directions(st.session_state.user_profile, diagnosis)
    for idx, card in enumerate(cards[:2]):
        st.markdown(
            f"""
            <div class="dashboard-card">
                <div class="card-title">{card["category"]}</div>
                <b>{card["display_name"]}</b>
                <div class="muted">{card["fit_reason"]}</div>
                <div class="muted">风险点：{card["risk_points"]}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("加入关注", key=f"right_reco_{st.session_state.get('watchlist_refresh_version', 0)}_{idx}_{card['display_name']}", width="stretch"):
            pseudo_code = f"DIRR{idx + 1}{abs(hash(card['display_name'])) % 10000:04d}"
            st.session_state.watchlist = add_watch_item(
                st.session_state.watchlist,
                {
                    "fund_name": card["display_name"],
                    "fund_code": pseudo_code,
                    "category": card["category"],
                    "reason": card["fit_reason"],
                    "status": "watching",
                    "notes": "右侧推荐方向，仅作研究观察。",
                },
            )
            persist_watchlist()
            mark_watchlist_refreshed()
            st.success("已加入关注。")
            st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)


def scripts_and_pool_table(fund: dict[str, Any] | None, analysis: Any | None) -> None:
    st.markdown("### 推演剧本")
    st.caption(SCRIPT_EXPLANATION)
    script_cols = st.columns(3)
    for idx, card in enumerate(build_script_cards(fund, analysis)):
        with script_cols[idx]:
            st.markdown(
                f"""
                <div class="script-box">
                    <b>{card["title"]}</b><br>
                    <span class="muted">{card["body"]}</span><br><br>
                    <b>判定依据：</b><span class="muted">{card["basis"]}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("### 风险提示")
    for warning in build_risk_warnings(fund, analysis):
        st.markdown(f'<div class="risk-box {analysis_risk_class(analysis)}">{warning["text"]}</div>', unsafe_allow_html=True)

    st.markdown("### 我的基金池统计")
    rows = []
    for item in st.session_state.fund_pool:
        rows.append(
            {
                "基金名称": item.get("name", "待确认"),
                "基金代码": item.get("code", "待确认"),
                "我的持仓金额": display_value(item.get("holding_amount"), decimals=2, thousands=True),
                "持有收益": display_value(item.get("holding_profit"), decimals=2, thousands=True),
                "持仓收益率": display_value(item.get("holding_return"), suffix="%", decimals=2),
                "当前净值": display_value(item.get("nav"), decimals=4),
                "风险评分": display_value(item.get("risk_score"), decimals=0),
                "趋势评分": display_value(item.get("trend_score"), decimals=0),
                "上涨概率": display_value(item.get("up_probability"), suffix="%", decimals=0),
                "建议操作": normalize_action_text(item.get("action")),
                "更新时间": item.get("updated_at") or "待确认",
                "数据标记": item.get("data_label") or ("示例数据" if item.get("is_example") else "用户数据"),
            }
        )
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def portfolio_panel() -> dict[str, Any]:
    st.markdown("### 当前组合诊断")
    diagnosis = diagnose_portfolio(st.session_state.fund_pool, st.session_state.user_profile)
    if diagnosis.get("status") != "ok":
        st.info(INSUFFICIENT_PORTFOLIO_MESSAGE)
        missing = diagnosis.get("missing_fields") or []
        if missing:
            st.warning("需要补充：" + "、".join(missing))
        return diagnosis

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.markdown(
            f"""
            <div class="dashboard-card">
                <div class="card-title">组合评分</div>
                <div class="score-value">{diagnosis["score"]}/100</div>
                <div class="muted">{diagnosis["portfolio_type"]}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col2:
        st.markdown(
            f"""
            <div class="dashboard-card">
                <div class="card-title">风险等级</div>
                <div class="score-value">{diagnosis["risk_level"]}</div>
                <div class="muted">成长 {diagnosis["growth_weight"]}% ｜ 防守 {diagnosis["defensive_weight"]}%</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col3:
        st.markdown(
            f"""
            <div class="dashboard-card">
                <div class="card-title">画像匹配度</div>
                <div class="score-value">{diagnosis["profile_match"]}</div>
                <div class="muted">基于周期、回撤和风险偏好</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col4:
        st.markdown(
            f"""
            <div class="dashboard-card">
                <div class="card-title">一句话总结</div>
                <div class="muted">{diagnosis["summary"]}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    detail_cols = st.columns(2)
    with detail_cols[0]:
        st.markdown("#### 主要优点")
        for item in diagnosis["strengths"]:
            st.markdown(f"- {item}")
    with detail_cols[1]:
        st.markdown("#### 主要问题")
        for item in diagnosis["issues"]:
            st.markdown(f"- {item}")

    st.markdown("### 组合优化方向")
    st.caption("以下仅为结构优化方向，不代表具体投资建议。")
    st.markdown("#### 当前结构")
    st.dataframe(
        pd.DataFrame([{"主题": theme, "占比": f"{weight:.1f}%"} for theme, weight in diagnosis["theme_weights"].items()]),
        hide_index=True,
        width="stretch",
    )
    opt_cols = st.columns(2)
    with opt_cols[0]:
        st.markdown("#### 风险来源")
        for item in diagnosis["risk_sources"]:
            st.markdown(f"- {item}")
    with opt_cols[1]:
        st.markdown("#### 可优化方向")
        for item in diagnosis["optimization_directions"]:
            st.markdown(f"- {item}")
    st.markdown("#### 下一步可补充的数据")
    for item in diagnosis["next_data_needed"]:
        st.markdown(f"- {item}")
    st.caption(diagnosis["ratio_example"])
    return diagnosis


def recommendation_panel(diagnosis: dict[str, Any]) -> None:
    st.markdown("### 可研究方向推荐")
    st.caption("以下为可研究方向，不构成投资建议。当前版本未接入真实行情，趋势说明仅为方向描述。")
    trigger = st.button("帮我找替代方向", width="stretch")
    current_risk_high = diagnosis.get("risk_level") == "高" or diagnosis.get("status") != "ok"
    if not trigger and not current_risk_high:
        st.caption("当前组合诊断未显示明显高风险，也可以点击按钮主动查看可研究方向。")
        return

    cards = recommend_directions(st.session_state.user_profile, diagnosis)
    cols = st.columns(3)
    for idx, card in enumerate(cards):
        with cols[idx]:
            st.markdown(
                f"""
                <div class="dashboard-card">
                    <div class="card-title">{card["category"]}</div>
                    <b>{card["display_name"]}</b>
                    <div class="muted">风险等级：{card["risk_level"]}</div>
                    <div class="muted">适合原因：{card["fit_reason"]}</div>
                    <div class="muted">对应用户画像：{card["suitable_for"]}</div>
                    <div class="muted">改善方向：{card["improves"]}</div>
                    <div class="muted">风险点：{card["risk_points"]}</div>
                    <div class="muted">观察指标：{card["watch_metrics"]}</div>
                    <div class="muted">趋势说明：{card["trend_summary"]}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button("加入关注方向", key=f"watch_reco_{idx}_{card['display_name']}"):
                pseudo_code = f"DIR{idx + 1}{abs(hash(card['display_name'])) % 10000:04d}"
                st.session_state.watchlist = add_watch_item(
                    st.session_state.watchlist,
                    {
                        "fund_name": card["display_name"],
                        "fund_code": pseudo_code,
                        "category": card["category"],
                        "reason": card["fit_reason"],
                        "status": "watching",
                        "notes": "内置候选方向，不是真实行情推荐。",
                    },
                )
                persist_watchlist()
                mark_watchlist_refreshed()
                st.success("已加入关注。")
                st.rerun()


def watchlist_panel() -> None:
    st.markdown("### 关注基金")
    status_labels = {"watching": "观察中", "held": "已转持仓", "ignored": "已忽略"}
    with st.form("watchlist_add_form"):
        col1, col2, col3 = st.columns(3)
        with col1:
            fund_name = st.text_input("关注基金/方向名称", key="watch_name")
            fund_code = st.text_input("基金代码或方向编号", key="watch_code")
        with col2:
            category = st.text_input("主题", key="watch_category")
            status = st.selectbox("状态", ["watching", "held", "ignored"], key="watch_status")
        with col3:
            reason = st.text_input("关注理由", key="watch_reason")
            notes = st.text_input("备注", key="watch_notes")
        submitted = st.form_submit_button("手动添加关注", width="stretch")
    if submitted:
        try:
            st.session_state.watchlist = add_watch_item(
                st.session_state.watchlist,
                {
                    "fund_name": fund_name,
                    "fund_code": fund_code,
                    "category": category,
                    "reason": reason,
                    "status": status,
                    "notes": notes,
                },
            )
            persist_watchlist()
            mark_watchlist_refreshed()
            st.success("已添加关注基金。")
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))

    if not st.session_state.watchlist:
        st.info("暂无关注基金。可以从分析结果或可研究方向中加入关注。")
        return

    for item in st.session_state.watchlist:
        code = item.get("fund_code")
        st.markdown(
            f"""
            <div class="fund-list-item">
                <b>{item.get("fund_name", "待确认")}</b>
                <div class="fund-code">{code} ｜ {item.get("category", "主题待确认")} ｜ {status_labels.get(item.get("status"), item.get("status"))}</div>
                <div class="muted">关注理由：{item.get("reason", "适合进一步观察")}</div>
                <div class="muted">添加时间：{item.get("added_at", "待确认")} ｜ 备注：{item.get("notes") or "暂无"}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        cols = st.columns([1, 1, 2])
        with cols[0]:
            if st.button("转为持仓", key=f"convert_{code}"):
                try:
                    st.session_state.watchlist, st.session_state.fund_pool, imported_code = convert_watch_to_holding(
                        st.session_state.watchlist, st.session_state.fund_pool, code
                    )
                    persist_watchlist()
                    persist_fund_pool()
                    mark_watchlist_refreshed()
                    st.session_state.pending_selected_code = imported_code
                    st.session_state.notice = "已转为持仓基金，可继续补充持仓数据。"
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
        with cols[1]:
            if st.button("取消关注", key=f"remove_watch_{code}"):
                st.session_state.watchlist = remove_watch_item(st.session_state.watchlist, code)
                persist_watchlist()
                mark_watchlist_refreshed()
                st.success("已取消关注。")
                st.rerun()
        with cols[2]:
            with st.form(f"watch_note_{code}"):
                new_note = st.text_input("添加备注", value=item.get("notes") or "", key=f"note_input_{code}")
                if st.form_submit_button("保存备注"):
                    st.session_state.watchlist = update_watch_notes(st.session_state.watchlist, code, new_note)
                    persist_watchlist()
                    mark_watchlist_refreshed()
                    st.success("已保存备注。")
                    st.rerun()


def daily_returns_panel() -> None:
    st.markdown("### 每日收益记录")
    default_record = build_record_from_fund_pool(st.session_state.fund_pool)
    with st.form("daily_return_form"):
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            record_date = st.date_input("日期", value=datetime.now().date())
        with col2:
            total_amount = st.number_input("总资产", value=float(default_record["total_amount"]), step=100.0)
        with col3:
            daily_profit = st.number_input("今日收益", value=float(default_record["daily_profit"]), step=10.0)
        with col4:
            daily_profit_rate = st.number_input("今日收益率（%）", value=float(default_record["daily_profit_rate"]), step=0.1)
        notes = st.text_input("记录备注")
        overwrite = st.checkbox("同一天已有记录时覆盖")
        submitted = st.form_submit_button("保存今日记录", type="primary", width="stretch")
    if submitted:
        record = {
            "date": record_date.isoformat(),
            "total_amount": total_amount,
            "daily_profit": daily_profit,
            "daily_profit_rate": daily_profit_rate,
            "notes": notes,
            "snapshot_funds": default_record["snapshot_funds"],
        }
        try:
            st.session_state.daily_returns = upsert_daily_return(
                st.session_state.daily_returns, record, overwrite=overwrite
            )
            persist_daily_returns()
            st.success("已保存每日收益记录。")
            st.rerun()
        except ValueError:
            st.warning("同一天已存在记录，请勾选覆盖后再保存。")

    if st.button("从当前基金池生成当天记录", type="primary", width="stretch"):
        record = build_record_from_fund_pool(st.session_state.fund_pool, notes="从当前基金池生成")
        try:
            st.session_state.daily_returns = upsert_daily_return(
                st.session_state.daily_returns, record, overwrite=True
            )
            persist_daily_returns()
            st.success("已从当前基金池生成当天记录。")
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))

    summary = summarize_daily_returns(st.session_state.daily_returns)
    metric_cols = st.columns(6)
    metric_cols[0].metric("累计收益", f"{summary['cumulative_profit']:.2f}")
    metric_cols[1].metric("平均日收益", f"{summary['average_daily_profit']:.2f}")
    metric_cols[2].metric("连续盈利", f"{summary['profit_streak']} 天")
    metric_cols[3].metric("连续亏损", f"{summary['loss_streak']} 天")
    metric_cols[4].metric("最大单日盈利", f"{summary['best_daily_profit']:.2f}")
    metric_cols[5].metric("最大单日亏损", f"{summary['worst_daily_profit']:.2f}")

    if summary["recent"]:
        st.markdown("#### 最近 7 天收益")
        st.dataframe(pd.DataFrame(summary["recent"]), hide_index=True, width="stretch")
    chart_data = to_chart_frame(st.session_state.daily_returns)
    if chart_data is None or chart_data.empty:
        st.info(NO_HISTORY_MESSAGE)
    else:
        st.markdown("#### 简单收益趋势图")
        st.line_chart(chart_data.set_index("date")[["daily_profit"]])


def primary_navigation() -> str:
    st.markdown("### 功能总览")
    return st.radio(
        "主功能入口",
        ["总览", "投资画像", "组合诊断", "关注与推荐", "收益记录"],
        horizontal=True,
        label_visibility="collapsed",
        key="primary_nav",
    )


def render_active_section(section: str, portfolio_diagnosis: dict[str, Any]) -> dict[str, Any]:
    if section == "总览":
        dashboard_panel(portfolio_diagnosis)
        return portfolio_diagnosis
    if section == "投资画像":
        investment_profile_panel()
        return portfolio_diagnosis
    if section == "组合诊断":
        current_fund = selected_fund()
        current_analysis = calculate_analysis_if_ready(current_fund)
        diagnosis = portfolio_panel()
        scripts_and_pool_table(current_fund, current_analysis)
        return diagnosis
    if section == "关注与推荐":
        diagnosis = diagnose_portfolio(st.session_state.fund_pool, st.session_state.user_profile)
        recommendation_panel(diagnosis)
        watchlist_panel()
        return diagnosis
    if section == "收益记录":
        daily_returns_panel()
        return portfolio_diagnosis
    return portfolio_diagnosis


initialize_state()
inject_styles()
render_welcome_toast()

notice = st.session_state.pop("notice", None)
if notice:
    st.success(notice)

title_col, mode_col, theme_col = st.columns([3.4, 1.45, 1])
with title_col:
    st.markdown("# FundPilot 基金领航")
    st.caption(APP_SUBTITLE)
with mode_col:
    st.radio(
        "预测风格 / 风险偏好",
        ["conservative", "balanced", "aggressive"],
        format_func=lambda value: {"conservative": "保守", "balanced": "平衡", "aggressive": "激进"}[value],
        horizontal=True,
        key="prediction_mode",
    )
with theme_col:
    st.radio(
        "显示模式",
        ["light", "dark"],
        format_func=lambda value: "浅色" if value == "light" else "深色",
        horizontal=True,
        key="theme_mode",
    )
st.markdown(f'<div class="disclaimer">{DISCLAIMER}</div>', unsafe_allow_html=True)
user_status_panel()

if not is_logged_in() and not should_allow_main_without_login():
    login_panel()
    st.stop()

portfolio_diagnosis = diagnose_portfolio(st.session_state.fund_pool, st.session_state.user_profile)
active_section = primary_navigation()
market_pulse_panel()

st.markdown("### 核心工作区")
left_col, middle_col, right_col = st.columns([1.15, 2.35, 1.25], gap="large")

with left_col:
    fund_pool_panel()
    compact_watchlist_panel()

current_fund = selected_fund()
current_analysis = calculate_analysis_if_ready(current_fund)

with middle_col:
    st.markdown("### 截图识别 / 手动添加")
    if current_fund is None:
        st.info(EMPTY_POOL_MESSAGE)
    else:
        st.markdown(f"#### 当前基金：{current_fund.get('name', '待确认')}（{current_fund.get('code', '待确认')}）")
    screenshot = screenshot_panel()
    confirmation_panel(current_fund, screenshot)
    pending_queue_panel()
    panel_fund, panel_analysis = analysis_state_fund()
    imported_analysis_panel(panel_fund, panel_analysis)

with right_col:
    panel_fund, panel_analysis = analysis_state_fund()
    if st.session_state.get("analysis_state", {}).get("visible") and panel_fund is not None:
        right_analysis_panel(panel_fund, panel_analysis)
    else:
        right_analysis_panel(selected_fund(), calculate_analysis_if_ready(selected_fund()))

st.markdown("---")
portfolio_diagnosis = render_active_section(active_section, portfolio_diagnosis)

st.caption("数据来源：当前版本仅使用手动录入和本地截图启发式分析，暂未接入真实行情接口。")
