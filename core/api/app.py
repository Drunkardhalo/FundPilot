from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core.api.analysis_api import router as analysis_router
from core.api.forecast_api import router as forecast_router
from core.api.fund_api import router as fund_router
from core.api.market_api import router as market_router
from core.api.user_api import router as user_router


app = FastAPI(title="FundPilot API", version="2.5.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"ok": True, "service": "FundPilot API", "version": "2.5.0"}


app.include_router(user_router)
app.include_router(fund_router)
app.include_router(analysis_router)
app.include_router(market_router)
app.include_router(forecast_router)
