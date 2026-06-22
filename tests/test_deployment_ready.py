from __future__ import annotations

from fund_trend.json_store import load_json, save_json


def test_json_store_creates_nested_data_dir_and_preserves_chinese(tmp_path):
    path = tmp_path / "data" / "nested" / "fund_pool.json"

    loaded = load_json(path, [{"name": "华夏人工智能ETF联接D"}])
    save_json(path, {"基金": "华夏人工智能ETF联接D"})

    assert loaded == [{"name": "华夏人工智能ETF联接D"}]
    assert path.exists()
    assert "华夏人工智能ETF联接D" in path.read_text(encoding="utf-8")


def test_json_store_backs_up_bad_json_and_restores_default(tmp_path):
    path = tmp_path / "data" / "watchlist.json"
    path.parent.mkdir(parents=True)
    path.write_text("{bad json", encoding="utf-8")

    loaded = load_json(path, [])

    assert loaded == []
    assert list(path.parent.glob("watchlist.json.bad-*"))
    assert path.read_text(encoding="utf-8") == "[]"


def test_cloud_deployment_files_are_present_and_port_aware():
    procfile = open("Procfile", encoding="utf-8").read()
    runtime = open("runtime.txt", encoding="utf-8").read()
    requirements = open("requirements.txt", encoding="utf-8").read()

    assert "streamlit run app.py" in procfile
    assert "--server.port=$PORT" in procfile
    assert "--server.address=0.0.0.0" in procfile
    assert runtime.strip() == "python-3.12"
    for package in ["streamlit", "pandas", "Pillow", "numpy", "pytest"]:
        assert package in requirements


def test_mobile_css_contains_no_horizontal_overflow_and_column_stack():
    app_source = open("app.py", encoding="utf-8").read()

    assert "@media (max-width: 900px)" in app_source
    assert "overflow-x: hidden" in app_source
    assert "flex-wrap: wrap" in app_source
    assert "width: 100% !important" in app_source
    assert "div.stButton > button" in app_source
