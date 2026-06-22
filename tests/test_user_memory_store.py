from fund_trend.user_memory_store import (
    DEFAULT_USER_MEMORY,
    clear_user_memory,
    has_user_memory,
    load_user_memory,
    memory_funds_for_pool,
    memory_last_inputs_as_fund,
    remember_fund_input,
    save_user_memory,
)


def test_load_user_memory_creates_default_when_missing(tmp_path):
    path = tmp_path / "user_memory.json"

    memory = load_user_memory(path)

    assert memory == DEFAULT_USER_MEMORY
    assert path.exists()


def test_save_and_load_user_memory(tmp_path):
    path = tmp_path / "user_memory.json"
    memory = remember_fund_input(
        DEFAULT_USER_MEMORY,
        {
            "name": "华夏人工智能ETF联接D",
            "code": "021580",
            "theme": "AI",
            "holding_amount": 400,
            "nav": 1.0234,
            "daily_return": 0.32,
            "return_1m": 5.79,
        },
    )
    save_user_memory(memory, path)

    loaded = load_user_memory(path)

    assert loaded["last_selected_funds"][0]["fund_code"] == "021580"
    assert loaded["last_inputs"]["fund_name"] == "华夏人工智能ETF联接D"
    assert loaded["last_inputs"]["position"] == "400"
    assert loaded["last_inputs"]["metrics"]["nav"] == 1.0234


def test_user_memory_json_corruption_is_backed_up(tmp_path):
    path = tmp_path / "user_memory.json"
    path.write_text("{bad json", encoding="utf-8")

    memory = load_user_memory(path)

    assert memory == DEFAULT_USER_MEMORY
    assert list(tmp_path.glob("user_memory.json.bad-*"))


def test_remember_fund_input_deduplicates_by_code_and_limits():
    memory = DEFAULT_USER_MEMORY
    for idx in range(10):
        memory = remember_fund_input(memory, {"name": f"基金{idx}", "code": f"00000{idx}", "holding_amount": idx})

    memory = remember_fund_input(memory, {"name": "基金9更新", "code": "000009", "holding_amount": 99})

    assert len(memory["last_selected_funds"]) == 8
    assert memory["last_selected_funds"][0]["fund_name"] == "基金9更新"
    assert memory["last_inputs"]["position"] == "99"


def test_memory_last_inputs_can_seed_form_without_ocr():
    memory = remember_fund_input(
        DEFAULT_USER_MEMORY,
        {
            "name": "永赢高端装备智选混合C",
            "code": "015790",
            "holding_amount": 500,
            "nav": 1.1,
            "return_3m": -2.3,
            "theme_heat": 72,
        },
    )

    fund = memory_last_inputs_as_fund(memory)

    assert fund["name"] == "永赢高端装备智选混合C"
    assert fund["code"] == "015790"
    assert fund["holding_amount"] == "500"
    assert fund["nav"] == 1.1
    assert fund["return_3m"] == -2.3
    assert fund["theme_heat"] == 72


def test_memory_funds_for_pool_marks_memory_data():
    memory = remember_fund_input(
        DEFAULT_USER_MEMORY,
        {
            "name": "华夏人工智能ETF联接D",
            "code": "021580",
            "theme": "AI",
            "holding_amount": 400,
            "nav": 1.02,
        },
    )

    funds = memory_funds_for_pool(memory)

    assert funds[0]["name"] == "华夏人工智能ETF联接D"
    assert funds[0]["code"] == "021580"
    assert funds[0]["holding_amount"] == "400"
    assert funds[0]["nav"] == 1.02
    assert funds[0]["is_memory"] is True
    assert funds[0]["data_label"] == "记忆数据"


def test_clear_user_memory_resets_file(tmp_path):
    path = tmp_path / "user_memory.json"
    memory = remember_fund_input(DEFAULT_USER_MEMORY, {"name": "用户基金", "code": "123456"})
    save_user_memory(memory, path)

    cleared = clear_user_memory(path)
    loaded = load_user_memory(path)

    assert cleared == DEFAULT_USER_MEMORY
    assert loaded == DEFAULT_USER_MEMORY
    assert has_user_memory(loaded) is False
