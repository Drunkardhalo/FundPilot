from fund_trend.dashboard import EMPTY_DASHBOARD_MESSAGE, build_dashboard_summary
from fund_trend.daily_return_store import summarize_daily_returns
from fund_trend.portfolio_analysis import diagnose_portfolio
from fund_trend.recommendation_engine import recommend_directions, recommendation_is_safe
from fund_trend.trend_data import fund_history_frame
from fund_trend.watchlist_store import add_watch_item, convert_watch_to_holding, remove_watch_item, update_watch_notes


def test_dashboard_empty_state_structure():
    summary = build_dashboard_summary([], [], [], {"status": "insufficient"})

    assert summary["has_data"] is False
    assert summary["empty_message"] == EMPTY_DASHBOARD_MESSAGE
    assert summary["holding_count"] == 0
    assert summary["watch_count"] == 0
    assert summary["ai_summary"] == "先添加基金，FundPilot 会帮你生成组合诊断。"


def test_dashboard_with_returns_and_counts():
    summary = build_dashboard_summary(
        [{"code": "021580"}],
        [{"fund_code": "DIR001"}],
        [
            {"date": "2026-06-16", "daily_profit": 10},
            {"date": "2026-06-17", "daily_profit": 5},
        ],
        {"status": "ok", "score": 82, "risk_level": "中"},
        today="2026-06-17",
    )

    assert summary["today_profit"] == 5
    assert summary["cumulative_profit"] == 15
    assert summary["recent_7_profit"] == 15
    assert summary["profit_streak"] == 2
    assert summary["holding_count"] == 1
    assert summary["watch_count"] == 1
    assert summary["portfolio_score"] == 82


def test_dashboard_loss_streak_summary_priority():
    summary = build_dashboard_summary(
        [{"code": "021580"}],
        [],
        [{"date": "2026-06-17", "daily_profit": -5}],
        {"status": "ok", "score": 80, "risk_level": "低"},
        today="2026-06-17",
    )

    assert "最近表现偏弱" in summary["ai_summary"]


def test_portfolio_insufficient_returns_missing_fields():
    diagnosis = diagnose_portfolio([{"name": "新基金", "code": "123456"}], {})

    assert diagnosis["status"] == "insufficient"
    assert "持仓金额" in diagnosis["missing_fields"]
    assert "日涨跌幅" in diagnosis["missing_fields"]
    assert "主题分类" in diagnosis["missing_fields"]
    assert "当前净值" in diagnosis["missing_fields"]
    assert "近期高低点" in diagnosis["missing_fields"]


def test_portfolio_beta_output_has_profile_match_and_next_data():
    diagnosis = diagnose_portfolio(
        [
            {
                "name": "AI基金",
                "code": "000001",
                "theme": "AI",
                "holding_amount": 800,
                "daily_return": 0.5,
                "nav": 1.0,
            },
            {
                "name": "宽基基金",
                "code": "000002",
                "theme": "宽基指数",
                "holding_amount": 200,
                "daily_return": 0.1,
                "nav": 1.0,
            },
        ],
        {"risk_preference": "稳健", "max_drawdown": "5%", "horizon": "短线：1个月内"},
    )

    assert diagnosis["status"] == "ok"
    assert 0 <= diagnosis["score"] <= 100
    assert diagnosis["profile_match"] in {"偏弱", "需谨慎观察", "需降低波动", "较匹配"}
    assert diagnosis["next_data_needed"]
    assert any("集中" in item or "波动" in item for item in diagnosis["issues"])


def test_recommend_tech_overweight_defensive_and_not_all_high_volatility():
    cards = recommend_directions(
        {"risk_preference": "激进", "horizon": "长线：1年以上", "preferred_tracks": ["AI"]},
        {"growth_weight": 90, "defensive_weight": 0, "theme_weights": {"AI": 90}},
    )

    assert any(card["category"] in {"红利", "债券", "宽基指数"} for card in cards)
    assert not all(card["category"] in {"AI/算力", "半导体", "美股科技", "港股科技", "医疗"} for card in cards)
    assert all("improves" in card and "watch_metrics" in card for card in cards)
    assert all(recommendation_is_safe(card) for card in cards)


def test_recommend_forbidden_words_absent():
    cards = recommend_directions(
        {"risk_preference": "稳健", "horizon": "中线：3-12个月", "preferred_tracks": ["红利"]},
        {"growth_weight": 30, "defensive_weight": 20, "theme_weights": {}},
    )

    rendered = str(cards)
    assert "必须买" not in rendered
    assert "保证收益" not in rendered
    assert "稳赚" not in rendered


def test_daily_beta_stats_average_recent_and_extremes():
    summary = summarize_daily_returns(
        [
            {"date": "2026-06-14", "daily_profit": 3},
            {"date": "2026-06-15", "daily_profit": 6},
            {"date": "2026-06-16", "daily_profit": -9},
            {"date": "2026-06-17", "daily_profit": -1},
        ]
    )

    assert len(summary["recent"]) == 4
    assert summary["average_daily_profit"] == -0.25
    assert summary["best_daily_profit"] == 6
    assert summary["worst_daily_profit"] == -9
    assert summary["loss_streak"] == 2


def test_no_history_data_does_not_create_fake_trend():
    assert fund_history_frame("000000", []) is None


def test_watchlist_beta_add_remove_convert_and_note_update():
    items = add_watch_item([], {"fund_name": "中证红利方向", "fund_code": "DIRRED", "category": "红利"})
    items = update_watch_notes(items, "DIRRED", "观察回撤")

    assert items[0]["notes"] == "观察回撤"

    items, fund_pool, code = convert_watch_to_holding(items, [], "DIRRED")

    assert code == "DIRRED"
    assert items[0]["status"] == "held"
    assert fund_pool[0]["theme"] == "红利"

    items = remove_watch_item(items, "DIRRED")
    assert items == []


def test_watchlist_does_not_duplicate_same_code():
    items = add_watch_item([], {"fund_name": "方向A", "fund_code": "DUP001", "notes": "旧"})
    items = add_watch_item(items, {"fund_name": "方向A更新", "fund_code": "DUP001", "notes": "新"})

    assert len(items) == 1
    assert items[0]["fund_name"] == "方向A更新"
    assert items[0]["notes"] == "新"
