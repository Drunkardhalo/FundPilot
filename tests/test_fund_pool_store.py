from fund_trend.fund_pool_store import load_fund_pool, save_fund_pool


def test_load_fund_pool_creates_empty_file_when_missing(tmp_path):
    path = tmp_path / "fund_pool.json"

    pool = load_fund_pool(path)

    assert pool == []
    assert path.exists()


def test_save_and_load_fund_pool_roundtrip(tmp_path):
    path = tmp_path / "fund_pool.json"
    pool = save_fund_pool(
        [
            {"name": "用户基金", "code": "123456", "holding_amount": 400},
            {"name": "无代码基金"},
        ],
        path,
    )

    loaded = load_fund_pool(path)

    assert len(pool) == 1
    assert loaded == [{"name": "用户基金", "code": "123456", "holding_amount": 400}]


def test_fund_pool_json_corruption_is_backed_up(tmp_path):
    path = tmp_path / "fund_pool.json"
    path.write_text("{bad json", encoding="utf-8")

    pool = load_fund_pool(path)

    assert pool == []
    assert list(tmp_path.glob("fund_pool.json.bad-*"))
