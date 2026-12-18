from __future__ import annotations

import httpx
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import session_factory
from app.services.storage import get_storage

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def liveness() -> dict:
    return {"status": "ok"}


@router.get("/readyz")
async def readiness() -> JSONResponse:
    checks: dict[str, bool] = {}
    try:
        async with session_factory()() as s:
            await s.execute(text("SELECT 1"))
        checks["database"] = True
    except Exception:
        checks["database"] = False
    checks["storage"] = await get_storage().ready()
    ok = all(checks.values())
    # The agent is reported but never fails readiness: without a model it uses the rules engine.
    agent = await agent_status()
    return JSONResponse(
        {"status": "ok" if ok else "degraded", "checks": checks, "agent": agent}, status_code=200 if ok else 503
    )


async def agent_status() -> dict:
    s = get_settings()
    if s.ai_provider != "litellm":
        return {"provider": "rules"}
    try:
        async with httpx.AsyncClient(base_url=s.litellm_base_url, timeout=3) as client:
            r = await client.get("/health/liveliness")
        reachable = r.status_code == 200
    except httpx.HTTPError:
        reachable = False
    return {
        "provider": "litellm",
        "model": s.litellm_model,
        "gateway_reachable": reachable,
        "note": None
        if reachable
        else "LiteLLM unreachable: replies come from the rules engine (logged as llm_fallback)",
    }
