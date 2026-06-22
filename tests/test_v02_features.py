from fund_trend.daily_return_store import (
    build_record_from_fund_pool,
    summarize_daily_returns,
    to_chart_frame,
    upsert_daily_return,
)
from fund_trend.portfolio_analysis import INSUFFICIENT_PORTFOLIO_MESSAGE, diagnose_portfolio
from fund_trend.profile_store import build_profile_card, load_profile, save_profile
from fund_trend.recommendation_engine import recommend_directions, recommendation_is_safe
from fund_trend.trend_data import NO_HISTORY_MESSAGE, fund_history_frame
from fund_trend.watchlist_store import add_watch_item, convert_watch_to_holding, remove_watch_item


def test_save_and_load_user_profile(tmp_path):
    path = tmp_path / "user_profile.json"
    profile = save_profile(
        {
            "amount_range": "1000-10000",
            "horizon": "长线：1年以上",
            "max_drawdown": "15%",
            "risk_preference": "平衡",
            "preferred_tracks": ["AI", "宽基指数"],
            "auto_invest": "是",
        },
        path,
    )

    loaded = load_profile(path)

    assert loaded["amount_range"] == "1000-10000"
    assert loaded["preferred_tracks"] == ["AI", "宽基指数"]
    assert profile["profile_card"]["investment_type"] == "平衡型"


def test_json_corruption_is_backed_up_for_profile(tmp_path):
    path = tmp_path / "user_profile.json"
    path.write_text("{bad json", encoding="utf-8")

    loaded = load_profile(path)

    assert loaded["amount_range"] == ""
    assert list(tmp_path.glob("user_profile.json.bad-*"))


def test_profile_card_maps_risk_and_type():
    card = build_profile_card(
        {
            "risk_preference": "稳健",
            "max_drawdown": "5%",
            "horizon": "短线：1个月内",
            "preferred_tracks": ["红利", "债券"],
        }
    )

    assert card["risk_level"] == "低-中"
    assert card["investment_type"] == "稳健型"
    assert card["portfolio_direction"] == "宽基 + 债券 + 红利"


def test_watchlist_add_remove_convert_and_deduplicate():
    items = []
    items = add_watch_item(items, {"fund_name": "AI算力方向", "fund_code": "DIR001", "category": "AI"})
    items = add_watch_item(items, {"fund_name": "AI算力方向更新", "fund_code": "DIR001", "reason": "继续观察"})

    assert len(items) == 1
    assert items[0]["fund_name"] == "AI算力方向更新"

    items, fund_pool, code = convert_watch_to_holding(items, [], "DIR001")

    assert code == "DIR001"
    assert fund_pool[0]["name"] == "AI算力方向更新"
    assert items[0]["status"] == "held"

    items = remove_watch_item(items, "DIR001")
    assert items == []


def test_daily_return_upsert_summary_and_overwrite():
    items = []
    items = upsert_daily_return(items, {"date": "2026-06-15", "daily_profit": 10, "total_amount": 1000})
    items = upsert_daily_return(items, {"date": "2026-06-16", "daily_profit": -5, "total_amount": 1000})
    items = upsert_daily_return(
        items,
        {"date": "2026-06-16", "daily_profit": -8, "total_amount": 1000},
        overwrite=True,
    )
    items = upsert_daily_return(items, {"date": "2026-06-17", "daily_profit": -2, "total_amount": 1000})
    summary = summarize_daily_returns(items)

    assert len(items) == 3
    assert summary["cumulative_profit"] == 0
    assert summary["best_daily_profit"] == 10
    assert summary["worst_daily_profit"] == -8
    assert summary["loss_streak"] == 2


def test_daily_return_duplicate_without_overwrite_raises():
    items = upsert_daily_return([], {"date": "2026-06-17", "daily_profit": 1})

    try:
        upsert_daily_return(items, {"date": "2026-06-17", "daily_profit": 2})
    except ValueError as exc:
        assert "同一天已存在记录" in str(exc)
    else:
        raise AssertionError("expected duplicate daily record to raise")


def test_build_record_from_fund_pool_snapshot():
    record = build_record_from_fund_pool(
        [
            {
                "name": "华夏人工智能ETF联接D",
                "code": "021580",
                "holding_amount": 400,
                "holding_profit": 5.79,
                "holding_return": 0.32,
                "daily_return": 0.12,
            }
        ]
    )

    assert record["total_amount"] == 400
    assert record["daily_profit"] == 5.79
    assert record["snapshot_funds"][0]["fund_code"] == "021580"


def test_portfolio_diagnosis_insufficient_data():
    diagnosis = diagnose_portfolio([{"name": "只填名称", "code": "123456"}], {})

    assert diagnosis["status"] == "insufficient"
    assert diagnosis["message"] == INSUFFICIENT_PORTFOLIO_MESSAGE


def test_portfolio_diagnosis_detects_tech_concentration_and_mismatch():
    pool = [
        {
            "name": "AI基金",
            "code": "000001",
            "theme": "AI",
            "holding_amount": 800,
            "return_1m": 8,
        },
        {
            "name": "半导体基金",
            "code": "000002",
            "theme": "半导体",
            "holding_amount": 200,
            "return_1m": 5,
        },
    ]
    profile = {"risk_preference": "稳健", "max_drawdown": "5%", "horizon": "短线：1个月内"}

    diagnosis = diagnose_portfolio(pool, profile)

    assert diagnosis["status"] == "ok"
    assert 0 <= diagnosis["score"] <= 100
    assert diagnosis["growth_weight"] == 100
    assert any("稳健画像" in issue for issue in diagnosis["issues"])


def test_recommend_aggressive_ai_user_gets_growth_direction():
    profile = {"risk_preference": "激进", "horizon": "长线：1年以上", "preferred_tracks": ["AI"]}
    cards = recommend_directions(profile, {"growth_weight": 20, "defensive_weight": 20, "theme_weights": {}})

    assert len(cards) == 3
    assert any(card["category"] in {"AI/算力", "半导体", "美股科技"} for card in cards)
    assert all(recommendation_is_safe(card) for card in cards)


def test_recommend_conservative_user_gets_defensive_direction():
    profile = {"risk_preference": "稳健", "horizon": "中线：3-12个月", "preferred_tracks": ["红利"]}
    cards = recommend_directions(profile, {"growth_weight": 25, "defensive_weight": 20, "theme_weights": {}})

    assert any(card["category"] in {"红利", "债券", "宽基指数"} for card in cards)
    assert all(recommendation_is_safe(card) for card in cards)


def test_recommend_tech_overweight_includes_defensive_direction():
    profile = {"risk_preference": "激进", "horizon": "长线：1年以上", "preferred_tracks": ["AI"]}
    cards = recommend_directions(profile, {"growth_weight": 85, "defensive_weight": 0, "theme_weights": {"AI": 85}})

    assert any(card["category"] in {"红利", "债券", "宽基指数"} for card in cards)


def test_trend_data_uses_manual_history_only():
    assert fund_history_frame("021580", []) is None
    assert NO_HISTORY_MESSAGE.startswith("暂无历史净值数据")

    records = [
        {
            "date": "2026-06-16",
            "snapshot_funds": [{"fund_code": "021580", "profit_rate": 0.2, "profit": 1.0}],
        },
        {
            "date": "2026-06-17",
            "snapshot_funds": [{"fund_code": "021580", "profit_rate": 0.4, "profit": 2.0}],
        },
    ]
    frame = fund_history_frame("021580", records)

    assert list(frame["profit_rate"]) == [0.2, 0.4]


def test_daily_chart_frame_requires_records():
    assert to_chart_frame([]) is None
    frame = to_chart_frame([{"date": "2026-06-17", "daily_profit": 3, "daily_profit_rate": 0.3}])
    assert list(frame["daily_profit"]) == [3]
