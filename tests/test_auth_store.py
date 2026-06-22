from fund_trend.auth_store import (
    clear_auth_session,
    load_auth_session,
    save_auth_session,
    sanitize_username,
    user_data_path,
)


def test_auth_session_save_load_and_logout(tmp_path):
    path = tmp_path / "user_session.json"

    session = save_auth_session("Drunk 用户", path)
    loaded = load_auth_session(path)

    assert session["logged_in"] is True
    assert loaded["logged_in"] is True
    assert loaded["username"] == "drunk_用户"
    assert loaded["display_name"] == "Drunk 用户"

    cleared = clear_auth_session(path)
    assert cleared["logged_in"] is False
    assert load_auth_session(path)["username"] == ""


def test_auth_rejects_blank_username(tmp_path):
    path = tmp_path / "user_session.json"

    try:
        save_auth_session("   ", path)
    except ValueError as exc:
        assert "请输入用户名" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("blank username should fail")


def test_user_data_path_is_sanitized_and_scoped():
    path = user_data_path("Drunk/../User", "fund_pool.json")

    assert path.name == "fund_pool.json"
    assert path.parent.name == "drunk_user"
    assert "users" in path.parts


def test_sanitize_username_keeps_safe_chinese_and_ascii():
    assert sanitize_username("  Alpha 用户 01 ") == "alpha_用户_01"
