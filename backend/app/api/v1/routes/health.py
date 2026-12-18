from __future__ import annotations

import time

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


_anthropic_check: tuple[float, dict] | None = None  # (checked_at, result), cached for 5 minutes


async def agent_status() -> dict:
    s = get_settings()
    if s.ai_provider == "anthropic":
        return await _anthropic_status()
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


async def _anthropic_status() -> dict:
    """Checks the key and model with GET /v1/models/{model} (free, no tokens), at most every 5 minutes."""
    global _anthropic_check
    s = get_settings()
    base = {"provider": "anthropic", "model": s.anthropic_model}
    if not s.anthropic_api_key:
        return base | {
            "api_key_set": False,
            "model_ok": False,
            "note": "ANTHROPIC_API_KEY is empty: replies come from the rules engine",
        }
    now = time.monotonic()
    if _anthropic_check and now - _anthropic_check[0] < 300:
        return _anthropic_check[1]
    note = None
    try:
        async with httpx.AsyncClient(base_url=s.anthropic_base_url, timeout=5) as client:
            r = await client.get(
                f"/v1/models/{s.anthropic_model}",
                headers={"x-api-key": s.anthropic_api_key, "anthropic-version": "2023-06-01"},
            )
        ok = r.status_code == 200
        if not ok:
            note = {401: "API key rejected", 404: f"unknown model {s.anthropic_model}"}.get(
                r.status_code, f"Anthropic API answered {r.status_code}"
            )
    except httpx.HTTPError:
        ok, note = False, "Anthropic API unreachable"
    result = base | {
        "api_key_set": True,
        "model_ok": ok,
        "note": None if ok else f"{note}: replies come from the rules engine (logged as llm_fallback)",
    }
    _anthropic_check = (now, result)
    return result
