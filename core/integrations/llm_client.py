from __future__ import annotations

import os
from typing import Any, Protocol


FORBIDDEN_LLM_WORDS = ("保证收益", "保证上涨", "稳赚", "必买", "必须买", "重仓买入")
DISCLAIMER = "仅供辅助参考，不构成投资建议"


class LLMClient(Protocol):
    provider: str

    def explain(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Return a safe explanation for fund analysis payload."""


class DisabledLLMClient:
    provider = "disabled"

    def explain(self, payload: dict[str, Any]) -> dict[str, Any]:
        return _safe_response(
            provider=self.provider,
            explanation="LLM 当前未启用，这是规则解释：请结合趋势评分、风险评分、用户画像和真实/手动数据来源综合观察。",
            suggestion="不同模式只改变风险偏好权重，不直接决定买卖。",
            confidence="low",
            enabled=False,
        )


class MockLLMClient:
    provider = "mock"

    def explain(self, payload: dict[str, Any]) -> dict[str, Any]:
        mode = payload.get("mode") or "balanced"
        risk_score = payload.get("risk_score")
        explanation = f"Mock LLM 解释：当前模式为 {mode}，风险评分为 {risk_score if risk_score is not None else '暂无'}。"
        suggestion = "可关注风险来源、数据完整性和短期波动，不作绝对投资动作判断。"
        return _safe_response(
            provider=self.provider,
            explanation=explanation,
            suggestion=suggestion,
            confidence="medium",
            enabled=True,
        )


class OptionalRemoteLLMClient:
    def __init__(self, provider: str, api_key: str | None):
        self.provider = provider
        self.api_key = api_key

    def explain(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.api_key:
            return _safe_response(
                provider=self.provider,
                explanation=f"{self.provider} LLM 已选择但未配置 API Key，返回规则解释。",
                suggestion="配置 API Key 后可启用自然语言解释层；当前仍仅基于规则输出。",
                confidence="low",
                enabled=False,
            )
        # Reserved integration point. We intentionally avoid adding provider-specific
        # network calls here until prompts, auditing, and rate-limit handling are ready.
        return _safe_response(
            provider=self.provider,
            explanation=f"{self.provider} LLM 接口已预留。当前版本为避免编造行情，只返回规则解释。",
            suggestion="LLM 只能解释已有数据和风险，不直接决定买卖。",
            confidence="low",
            enabled=True,
        )


def get_llm_client() -> LLMClient:
    enabled = os.getenv("FUNDPILOT_LLM_ENABLED", "false").lower() == "true"
    if not enabled:
        return DisabledLLMClient()
    provider = os.getenv("FUNDPILOT_LLM_PROVIDER", "mock").lower()
    if provider == "mock":
        return MockLLMClient()
    if provider in {"openai", "deepseek", "qwen"}:
        return OptionalRemoteLLMClient(provider, os.getenv("FUNDPILOT_LLM_API_KEY"))
    return DisabledLLMClient()


def sanitize_llm_text(text: str) -> str:
    clean = str(text or "")
    for word in FORBIDDEN_LLM_WORDS:
        clean = clean.replace(word, "不作绝对投资判断")
    return clean


def _safe_response(*, provider: str, explanation: str, suggestion: str, confidence: str, enabled: bool) -> dict[str, Any]:
    return {
        "ok": True,
        "provider": provider,
        "enabled": enabled,
        "explanation": sanitize_llm_text(explanation),
        "suggestion": sanitize_llm_text(f"{suggestion}。{DISCLAIMER}"),
        "confidence": confidence,
        "disclaimer": DISCLAIMER,
    }
