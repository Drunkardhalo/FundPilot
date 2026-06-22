from PIL import Image, ImageDraw

from fund_trend.screenshot import analyze_chart_shape, detect_fund_screenshot, extract_text_fields


def test_extract_text_fields_from_ocr_like_text():
    text = """
    华夏人工智能ETF联接D 021580
    当前净值 1.0234
    日涨跌幅 +1.2% 近1月 +5.6% 近3月 -2.3% 近1年 18.8%
    持仓金额 400 持仓收益 321.45 收益率 +3.2%
    最近高点 1.1200 最近低点 0.9800 主题热度 82
    """

    fields = extract_text_fields(text)

    assert fields["基金名称"] == "华夏人工智能ETF联接D"
    assert fields["基金代码"] == "021580"
    assert fields["当前净值"] == "1.0234"
    assert fields["日涨跌幅"] == "+1.2%"
    assert fields["近1月涨跌幅"] == "+5.6%"
    assert fields["近3月涨跌幅"] == "-2.3%"
    assert fields["近1年涨跌幅"] == "18.8%"
    assert fields["我的持仓金额"] == "400"
    assert fields["我的持仓收益"] == "321.45"
    assert fields["我的持仓收益率"] == "+3.2%"
    assert fields["最近高点净值"] == "1.1200"
    assert fields["最近低点净值"] == "0.9800"
    assert fields["主题热度"] == "82"
    assert fields["_meta"]["近1月涨跌幅"]["confidence"] == "high"


def test_extract_fund_name_and_code_from_same_line():
    fields = extract_text_fields("华夏人工智能ETF联接D | 021580")

    assert fields["基金名称"] == "华夏人工智能ETF联接D"
    assert fields["基金代码"] == "021580"
    assert fields["_meta"]["基金名称"]["confidence"] == "high"


def test_uncertain_fund_name_is_marked_as_suspected():
    fields = extract_text_fields("华夏人工智能赛道D 021580")

    assert fields["基金代码"] == "021580"
    assert fields["疑似基金名称"] == "华夏人工智能赛道D"
    assert "基金名称" not in fields
    assert fields["_meta"]["疑似基金名称"]["confidence"] == "low"


def test_extract_percent_same_line():
    fields = extract_text_fields("近1月涨跌幅 5.79%")

    assert fields["近1月涨跌幅"] == "5.79%"
    assert fields["_meta"]["近1月涨跌幅"]["source_text"]


def test_extract_percent_next_line():
    fields = extract_text_fields("近1月涨跌幅\n5.79%")

    assert fields["近1月涨跌幅"] == "5.79%"


def test_extract_percent_split_lines():
    fields = extract_text_fields("近1月\n涨跌幅\n5.79%")

    assert fields["近1月涨跌幅"] == "5.79%"


def test_extract_negative_daily_return():
    fields = extract_text_fields("日涨跌幅 -0.32%")

    assert fields["日涨跌幅"] == "-0.32%"


def test_extract_chinese_up_down_percent_formats():
    up = extract_text_fields("今日涨跌幅 涨0.32%")
    down = extract_text_fields("估算涨跌幅 跌1.25%")

    assert up["日涨跌幅"] == "+0.32%"
    assert down["日涨跌幅"] == "-1.25%"


def test_extract_holding_return_rate():
    fields = extract_text_fields("持仓收益率 +3.21%")

    assert fields["我的持仓收益率"] == "+3.21%"
    assert "我的持仓收益" not in fields


def test_fallback_maps_percentages_by_order_when_enough_values():
    fields = extract_text_fields("+0.32% +5.79% -3.20% 8.10% +3.21%")

    assert fields["日涨跌幅"] == "+0.32%"
    assert fields["近1月涨跌幅"] == "+5.79%"
    assert fields["近3月涨跌幅"] == "-3.20%"
    assert fields["近1年涨跌幅"] == "8.10%"
    assert fields["我的持仓收益率"] == "+3.21%"
    assert fields["_meta"]["日涨跌幅"]["confidence"] == "low"


def test_fallback_does_not_fill_when_percentages_are_insufficient():
    fields = extract_text_fields("+0.32% +5.79%")

    assert "日涨跌幅" not in fields
    assert "近1月涨跌幅" not in fields
    assert "_meta" not in fields


def test_extract_nav_amount_profit_high_low_and_heat_aliases():
    text = """
    最新净值 1.1111
    持有金额 1,234.56
    持有收益 -12.34
    近期高点 1.3000
    近期低点 0.9000
    主题热度 76
    """
    fields = extract_text_fields(text)

    assert fields["当前净值"] == "1.1111"
    assert fields["我的持仓金额"] == "1234.56"
    assert fields["我的持仓收益"] == "-12.34"
    assert fields["最近高点净值"] == "1.3000"
    assert fields["最近低点净值"] == "0.9000"
    assert fields["主题热度"] == "76"


def test_chart_shape_detects_rising_line():
    image = Image.new("RGB", (320, 220), "white")
    draw = ImageDraw.Draw(image)
    points = [(20, 170), (80, 150), (140, 132), (200, 108), (260, 82), (300, 62)]
    draw.line(points, fill="black", width=4)

    shape = analyze_chart_shape(image)

    assert shape.chart_shape in {"上行创新高", "震荡上行"}
    assert shape.higher_high is True
    assert shape.confidence >= 35


def test_unrelated_ocr_text_is_not_treated_as_fund_screenshot():
    fields = extract_text_fields("晚餐菜单 牛肉面 西红柿鸡蛋 今日天气晴朗")
    is_fund, notes = detect_fund_screenshot("晚餐菜单 牛肉面 西红柿鸡蛋 今日天气晴朗", fields)

    assert is_fund is False
    assert notes == []


def test_fund_asset_detail_ocr_text_allows_confirmation_flow():
    text = "资产详情 华夏人工智能ETF联接D 021580 当前净值 1.0234 持有收益 5.79 业绩走势"
    fields = extract_text_fields(text)
    is_fund, notes = detect_fund_screenshot(text, fields)

    assert is_fund is True
    assert fields["基金代码"] == "021580"
    assert fields["当前净值"] == "1.0234"
    assert notes
