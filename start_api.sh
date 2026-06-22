#!/usr/bin/env bash
set -euo pipefail

PORT="${PORT:-8000}"
export FUNDPILOT_MARKET_ALLOW_MOCK="${FUNDPILOT_MARKET_ALLOW_MOCK:-true}"
export FUNDPILOT_LLM_ENABLED="${FUNDPILOT_LLM_ENABLED:-false}"
uvicorn core.api.app:app --host 0.0.0.0 --port "${PORT}"
