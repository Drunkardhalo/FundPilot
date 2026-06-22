from __future__ import annotations

import re
from dataclasses import dataclass
from io import BytesIO

import numpy as np
from PIL import Image, ImageOps


@dataclass(frozen=True)
class ScreenshotAnalysis:
    ocr_available: bool
    raw_text: str
    extracted_fields: dict[str, object]
    chart_shape: str
    created_new_high: bool
    high_pullback: bool
    higher_low: bool
    higher_high: bool
    confidence: int
    notes: list[str]
    is_fund_screenshot: bool = True
    confidence_label: str = "medium"


def analyze_screenshot(uploaded_file) -> ScreenshotAnalysis:
    image_bytes = uploaded_file.getvalue()
    image = Image.open(BytesIO(image_bytes)).convert("RGB")
    raw_text, ocr_available = _try_ocr(image)
    extracted_fields = extract_text_fields(raw_text)
    is_fund, feature_notes = detect_fund_screenshot(raw_text, extracted_fields)
    notes = []
    if not ocr_available:
        notes.append("本地未检测到可用 OCR 库，已进入上传截图 + 手动校正模式。")
    if not is_fund:
        notes.append("未识别到基金持仓截图，请上传基金资产详情页或手动录入。")
        return ScreenshotAnalysis(
            ocr_available=ocr_available,
            raw_text=raw_text,
            extracted_fields={},
            chart_shape="未识别到基金持仓截图",
            created_new_high=False,
            high_pullback=False,
            higher_low=False,
            higher_high=False,
            confidence=5,
            notes=notes,
            is_fund_screenshot=False,
            confidence_label="very_low",
        )

    shape = analyze_chart_shape(image)
    if shape.confidence < 45:
        notes.append("走势图区域识别置信度较低，请以手动校正为准。")
    if raw_text:
        notes.append("已从截图文字中尝试提取基金名称、代码和涨跌幅字段。")
    else:
        notes.append("未识别到可用文字，仍可根据截图预览手动录入。")
    notes.extend(feature_notes)

    return ScreenshotAnalysis(
        ocr_available=ocr_available,
        raw_text=raw_text,
        extracted_fields=extracted_fields,
        chart_shape=shape.chart_shape,
        created_new_high=shape.created_new_high,
        high_pullback=shape.high_pullback,
        higher_low=shape.higher_low,
        higher_high=shape.higher_high,
        confidence=shape.confidence,
        notes=notes,
        is_fund_screenshot=True,
        confidence_label="medium" if shape.confidence < 70 else "high",
    )


PERCENT_VALUE_RE = r"(?:[+\-]\s*)?(?:涨|跌)?\s*\d+(?:\.\d+)?\s*%"
NUMBER_VALUE_RE = r"[-+]?\d+(?:,\d{3})*(?:\.\d+)?"
FUND_NAME_STRONG_KEYWORDS = ("基金", "ETF", "联接", "指数", "混合", "股票", "债券", "QDII", "LOF")
FUND_NAME_WEAK_SUFFIXES = ("A", "C", "D")
FUND_SCREENSHOT_KEYWORDS = (
    "持有收益",
    "昨日收益",
    "收益率",
    "单位净值",
    "当前净值",
    "最新净值",
    "涨跌幅",
    "资产详情",
    "业绩走势",
    "累计盈亏",
)
FUND_SCREENSHOT_WEAK_KEYWORDS = ("基金", "ETF", "联接", "混合", "股票", "债券", "指数", "QDII", "LOF", "金额")
NON_NAME_KEYWORDS = (
    "当前净值",
    "单位净值",
    "最新净值",
    "涨跌幅",
    "近1月",
    "近一月",
    "近3月",
    "近三月",
    "近1年",
    "近一年",
    "持仓",
    "持有",
    "收益",
    "市值",
    "金额",
    "高点",
    "低点",
    "热度",
    "评分",
    "风险",
)
FIELD_BOUNDARY_RE = re.compile(
    r"(当前净值|单位净值|最新净值|日涨跌幅|今日涨跌幅|估算涨跌幅|近1月|近一月|近3月|近三月|近1年|近一年|持仓金额|持有金额|市值|持有收益|持仓收益|收益率|高点|低点|主题热度|热度)"
)


def detect_fund_screenshot(text: str, extracted_fields: dict[str, object] | None = None) -> tuple[bool, list[str]]:
    raw_text = text or ""
    normalized = re.sub(r"\s+", "", raw_text).upper()
    fields = extracted_fields or {}
    notes: list[str] = []

    if fields.get("基金代码") or fields.get("fund_code") or re.search(r"(?<!\d)\d{6}(?!\d)", raw_text):
        notes.append("命中基金代码特征。")
        return True, notes

    if fields.get("基金名称"):
        notes.append("命中基金名称特征。")
        return True, notes

    strong_keyword_hits = [keyword for keyword in FUND_SCREENSHOT_KEYWORDS if keyword.upper() in normalized]
    if strong_keyword_hits:
        notes.append("命中基金截图字段：" + "、".join(strong_keyword_hits[:3]) + "。")
        return True, notes

    weak_keyword_hits = [keyword for keyword in FUND_SCREENSHOT_WEAK_KEYWORDS if keyword.upper() in normalized]
    if len(weak_keyword_hits) >= 2:
        notes.append("命中基金名称/页面关键词：" + "、".join(weak_keyword_hits[:3]) + "。")
        return True, notes

    return False, notes


def extract_text_fields(text: str) -> dict[str, object]:
    fields: dict[str, object] = {}
    meta: dict[str, dict[str, str]] = {}
    raw_text = text or ""
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    normalized = re.sub(r"\s+", " ", text or "").strip()

    alias_map = {
        "基金名称": "fund_name",
        "疑似基金名称": "fund_name",
        "基金代码": "fund_code",
        "当前净值": "nav",
        "日涨跌幅": "daily_change",
        "我的持仓金额": "holding_value",
    }

    def set_field(label: str, value: str, source_text: str, confidence: str) -> None:
        if not value or label in fields:
            return
        fields[label] = value
        alias = alias_map.get(label)
        if alias and alias not in fields:
            fields[alias] = value
        meta[label] = {
            "value": value,
            "source_text": source_text.strip(),
            "confidence": confidence,
        }
        if alias:
            meta[alias] = {
                "value": value,
                "source_text": source_text.strip(),
                "confidence": confidence,
            }

    code_match = re.search(r"(?<!\d)(\d{6})(?!\d)", normalized)
    if code_match:
        set_field("基金代码", code_match.group(1), code_match.group(0), "high")

    _extract_fund_identity(lines, normalized, set_field)

    percent_patterns = {
        "日涨跌幅": r"(?:日涨跌幅|今日涨跌幅|估算涨跌幅|日涨幅|今日涨跌|估算涨跌|今日收益率)(?:\s|:|：|涨跌幅|收益率|[^\d+\-涨跌%]){0,30}(" + PERCENT_VALUE_RE + ")",
        "近1月涨跌幅": r"(?:近1月涨跌幅|近一月涨跌幅|近1个月涨跌幅|近一个月涨跌幅|近1月|近一月|近1个月|近一个月)(?:\s|:|：|涨跌幅|[^\d+\-涨跌%]){0,30}(" + PERCENT_VALUE_RE + ")",
        "近3月涨跌幅": r"(?:近3月涨跌幅|近三月涨跌幅|近3个月涨跌幅|近三个月涨跌幅|近3月|近三月|近3个月|近三个月)(?:\s|:|：|涨跌幅|[^\d+\-涨跌%]){0,30}(" + PERCENT_VALUE_RE + ")",
        "近1年涨跌幅": r"(?:近1年涨跌幅|近一年涨跌幅|近1年|近一年)(?:\s|:|：|涨跌幅|[^\d+\-涨跌%]){0,30}(" + PERCENT_VALUE_RE + ")",
        "我的持仓收益率": r"(?:持仓收益率|持有收益率|我的持仓收益率|我的持有收益率|收益率)(?:\s|:|：|[^\d+\-涨跌%]){0,30}(" + PERCENT_VALUE_RE + ")",
    }
    for label, pattern in percent_patterns.items():
        match = re.search(pattern, normalized)
        if match:
            set_field(label, _normalize_percent(match.group(1)), match.group(0), "high")

    percent_fallback_labels = ["日涨跌幅", "近1月涨跌幅", "近3月涨跌幅", "近1年涨跌幅", "我的持仓收益率"]
    missing_percent_labels = [label for label in percent_fallback_labels if label not in fields]
    if missing_percent_labels:
        percent_values = re.findall(PERCENT_VALUE_RE, normalized)
        labels = ["日涨跌幅", "近1月涨跌幅", "近3月涨跌幅", "近1年涨跌幅", "我的持仓收益率"]
        if len(percent_values) >= len(labels):
            for label, value in zip(labels, percent_values):
                set_field(label, _normalize_percent(value), value, "low")

    nav_match = re.search(r"(?:当前净值|单位净值|最新净值)(?:\s|:|：|[^\d+\-]){0,20}(" + NUMBER_VALUE_RE + ")", normalized)
    if nav_match:
        set_field("当前净值", nav_match.group(1).replace(",", ""), nav_match.group(0), "high")

    amount_match = re.search(r"(?:持仓金额|我的持仓金额|持有金额|市值)(?:\s|:|：|[^\d+\-]){0,20}(" + NUMBER_VALUE_RE + ")", normalized)
    if amount_match:
        set_field("我的持仓金额", amount_match.group(1).replace(",", ""), amount_match.group(0), "high")

    profit_match = re.search(r"(?:持有收益(?!率)|持仓收益(?!率)|我的持仓收益(?!率)|我的持有收益(?!率))(?:\s|:|：|[^\d+\-]){0,20}(" + NUMBER_VALUE_RE + ")", normalized)
    if profit_match:
        set_field("我的持仓收益", profit_match.group(1).replace(",", ""), profit_match.group(0), "high")

    high_match = re.search(r"(?:最近高点净值|近期高点净值|最近高点|近期高点|高点净值|最高净值|高点)(?:\s|:|：|[^\d+\-]){0,20}(" + NUMBER_VALUE_RE + ")", normalized)
    if high_match:
        set_field("最近高点净值", high_match.group(1).replace(",", ""), high_match.group(0), "medium")

    low_match = re.search(r"(?:最近低点净值|近期低点净值|最近低点|近期低点|低点净值|最低净值|低点)(?:\s|:|：|[^\d+\-]){0,20}(" + NUMBER_VALUE_RE + ")", normalized)
    if low_match:
        set_field("最近低点净值", low_match.group(1).replace(",", ""), low_match.group(0), "medium")

    heat_match = re.search(r"(?:主题热度|热度)[^\d-]*([0-9]{1,3})", normalized)
    if heat_match:
        set_field("主题热度", heat_match.group(1), heat_match.group(0), "medium")

    if meta:
        fields["_meta"] = meta
    return fields


def _normalize_percent(value: str) -> str:
    cleaned = re.sub(r"\s+", "", value)
    sign = ""
    if cleaned.startswith("涨"):
        sign = "+"
        cleaned = cleaned[1:]
    elif cleaned.startswith("跌"):
        sign = "-"
        cleaned = cleaned[1:]
    if cleaned.startswith("+") or cleaned.startswith("-"):
        return cleaned
    return f"{sign}{cleaned}" if sign else cleaned


def _extract_fund_identity(lines, normalized: str, set_field) -> None:
    for line in lines:
        code_match = re.search(r"(?<!\d)(\d{6})(?!\d)", line)
        if not code_match:
            continue
        for candidate in _name_candidates_around_code(line, code_match):
            if _is_strong_fund_name(candidate):
                set_field("基金名称", candidate, line, "high")
                return
        for candidate in _name_candidates_around_code(line, code_match):
            if _is_possible_fund_name(candidate):
                set_field("疑似基金名称", candidate, line, "low")
                return
        continue

    for line in lines:
        candidate = _clean_fund_name(line)
        if _is_strong_fund_name(candidate):
            set_field("基金名称", candidate, line, "medium")
            return

    fallback_match = re.search(
        r"([\u4e00-\u9fa5A-Za-z0-9]{4,}(?:ETF|基金|股票|混合|联接|指数|债券|QDII|LOF)[\u4e00-\u9fa5A-Za-z0-9]*)",
        normalized,
        flags=re.IGNORECASE,
    )
    if fallback_match:
        candidate = _clean_fund_name(fallback_match.group(1))
        if _is_strong_fund_name(candidate):
            set_field("基金名称", candidate, fallback_match.group(0), "medium")
            return

    for line in lines:
        candidate = _clean_fund_name(line)
        if _is_possible_fund_name(candidate):
            set_field("疑似基金名称", candidate, line, "low")
            return


def _clean_fund_name(raw: str) -> str:
    raw = FIELD_BOUNDARY_RE.split(raw)[0]
    cleaned = re.sub(r"(?<!\d)\d{6}(?!\d)", " ", raw)
    cleaned = re.sub(r"(?:基金名称|产品名称|名称)", " ", cleaned)
    cleaned = re.sub(r"[|｜丨/\\·•【】\[\]（）()<>《》:：,，;；]", " ", cleaned)
    cleaned = re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9 ]+", " ", cleaned)
    cleaned = re.sub(r"\s+", "", cleaned)
    return cleaned.strip()


def _name_candidates_around_code(line: str, code_match: re.Match[str]) -> list[str]:
    segments = [line[: code_match.start()], line[code_match.end() :], line]
    candidates: list[str] = []
    for segment in segments:
        candidate = _clean_fund_name(segment)
        if candidate and candidate not in candidates:
            candidates.append(candidate)
    return candidates


def _is_strong_fund_name(candidate: str) -> bool:
    if not _is_possible_fund_name(candidate):
        return False
    upper = candidate.upper()
    return any(keyword.upper() in upper for keyword in FUND_NAME_STRONG_KEYWORDS)


def _is_possible_fund_name(candidate: str) -> bool:
    if len(candidate) < 4:
        return False
    if not re.search(r"[\u4e00-\u9fa5]", candidate):
        return False
    if any(keyword in candidate for keyword in NON_NAME_KEYWORDS):
        return False
    if re.fullmatch(r"\d+(?:\.\d+)?", candidate):
        return False
    if any(candidate.upper().endswith(suffix) for suffix in FUND_NAME_WEAK_SUFFIXES):
        return True
    return len(candidate) >= 6


@dataclass(frozen=True)
class ChartShape:
    chart_shape: str
    created_new_high: bool
    high_pullback: bool
    higher_low: bool
    higher_high: bool
    confidence: int


def analyze_chart_shape(image: Image.Image) -> ChartShape:
    gray = ImageOps.grayscale(image)
    width, height = gray.size
    lower_crop = gray.crop((0, int(height * 0.28), width, int(height * 0.88)))
    arr = np.asarray(lower_crop, dtype=np.float32)

    col_darkness = 255 - arr.mean(axis=0)
    if col_darkness.max() <= 0:
        return ChartShape("无法识别走势", False, False, False, False, 10)

    threshold = np.percentile(col_darkness, 68)
    active_cols = np.where(col_darkness >= threshold)[0]
    if len(active_cols) < max(12, width * 0.08):
        return ChartShape("走势区域不明显", False, False, False, False, 25)

    buckets = np.array_split(active_cols, 6)
    y_points: list[float] = []
    for bucket in buckets:
        if len(bucket) == 0:
            continue
        sub = arr[:, bucket]
        darkness = 255 - sub
        rows = np.arange(sub.shape[0], dtype=np.float32)
        weights = np.maximum(darkness.mean(axis=1), 0)
        if weights.sum() == 0:
            y_points.append(float(sub.shape[0] / 2))
        else:
            y_points.append(float((rows * weights).sum() / weights.sum()))

    if len(y_points) < 4:
        return ChartShape("走势区域不明显", False, False, False, False, 25)

    first = np.mean(y_points[:2])
    middle = np.mean(y_points[2:4])
    last = np.mean(y_points[-2:])
    min_left = min(y_points[:3])
    min_right = min(y_points[3:])
    max_left = max(y_points[:3])
    max_right = max(y_points[3:])

    # In image coordinates lower y means higher price.
    rising = last < first - 3
    falling = last > first + 3
    created_new_high = y_points[-1] <= min(y_points) + 2 and rising
    high_pullback = min_right < min_left and y_points[-1] > min_right + 4
    higher_low = max_right < max_left - 2
    higher_high = min_right < min_left - 2

    if created_new_high:
        chart_shape = "上行创新高"
    elif high_pullback:
        chart_shape = "高位回调"
    elif rising and higher_low:
        chart_shape = "震荡上行"
    elif falling:
        chart_shape = "震荡走弱"
    else:
        chart_shape = "横盘震荡"

    confidence = int(min(88, max(35, abs(last - first) * 3 + len(active_cols) / max(width, 1) * 45)))
    return ChartShape(
        chart_shape=chart_shape,
        created_new_high=created_new_high,
        high_pullback=high_pullback,
        higher_low=higher_low,
        higher_high=higher_high,
        confidence=confidence,
    )


def _try_ocr(image: Image.Image) -> tuple[str, bool]:
    try:
        import pytesseract  # type: ignore
    except Exception:
        return "", False

    try:
        text = pytesseract.image_to_string(image, lang="chi_sim+eng")
    except Exception:
        try:
            text = pytesseract.image_to_string(image)
        except Exception:
            return "", True
    return text.strip(), True
