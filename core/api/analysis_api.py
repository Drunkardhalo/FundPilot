from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends

from core.api.deps import get_analytics_service
from core.api.schemas import AnalysisPayload, LLMPayload
from core.integrations.llm_client import get_llm_client
from core.services.analytics_service import AnalyticsService


router = APIRouter(tags=["analysis"])


def _analysis_to_dict(analysis) -> dict:
    if analysis is None:
        return {"status": "insufficient_data", "message": "数据不足，需补充净值或涨跌幅后再分析。"}
    data = asdict(analysis)
    data["status"] = "ok"
    return data


@router.post("/api/analyze/risk")
def analyze_risk(payload: AnalysisPayload, service: AnalyticsService = Depends(get_analytics_service)):
    analysis = service.analyze(payload.fund)
    return {"ok": True, "risk": service.risk_view(analysis), "analysis": _analysis_to_dict(analysis)}


@router.post("/api/analyze/trend")
def analyze_trend(payload: AnalysisPayload, service: AnalyticsService = Depends(get_analytics_service)):
    analysis = service.analyze(payload.fund)
    return {"ok": True, "analysis": _analysis_to_dict(analysis)}


@router.post("/api/analyze/mode")
def analyze_mode(payload: AnalysisPayload, service: AnalyticsService = Depends(get_analytics_service)):
    analysis = service.analyze(payload.fund)
    if analysis is None:
        return {"ok": True, "mode": payload.mode or "balanced", "analysis": _analysis_to_dict(None), "prediction": None}
    prediction = service.prediction_view(analysis, payload.fund, mode=payload.mode)
    return {
        "ok": True,
        "mode": prediction.mode,
        "analysis": _analysis_to_dict(analysis),
        "prediction": {
            "mode": prediction.mode,
            "explanation": prediction.explanation,
            "up_probability": prediction.up_probability,
            "sideways_probability": prediction.sideways_probability,
            "down_probability": prediction.down_probability,
            "action_bias": prediction.action_bias,
            "reason_summary": prediction.reason_summary,
            "risk_reminder": prediction.risk_reminder,
            "suitable_for": prediction.suitable_for,
            "mode_cards": prediction.mode_cards,
            "consensus_note": prediction.consensus_note,
            "conservative_view": prediction.conservative_view,
            "balanced_view": prediction.balanced_view,
            "aggressive_view": prediction.aggressive_view,
        },
    }


@router.post("/api/llm/explain")
def llm_explain_mock(payload: LLMPayload):
    response = get_llm_client().explain(payload.model_dump())
    response["input"] = payload.model_dump()
    return response
