"""The owner's negotiation agent: LLM (optional) + rules fallback + code guardrails."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Awaitable, Callable

import httpx

from app.core.config import get_settings
from app.services.negotiation import guardrails, llm, rules
from app.services.negotiation.types import AgentDecision, NegotiationContext

log = logging.getLogger(__name__)

# Tests can swap the LLM call for a fake model.
LLMDecider = Callable[[NegotiationContext], Awaitable[AgentDecision]]
_llm_override: LLMDecider | None = None


def set_llm_override(fn: LLMDecider | None) -> None:
    global _llm_override
    _llm_override = fn


async def run_agent(ctx: NegotiationContext) -> AgentDecision:
    s = get_settings()
    # Checked in code before any model sees the message: an amount in another currency is never
    # negotiated as if it were in the owner's currency.
    if ctx.message and (reply := rules.foreign_currency_reply(ctx.message, ctx.limits.currency)):
        return AgentDecision(reply=reply, proposal=None, source="rules")
    decision: AgentDecision | None = None
    if s.ai_provider in ("anthropic", "litellm") or _llm_override is not None:
        started = time.perf_counter()
        try:
            decision = await (_llm_override or llm.decide)(ctx)
            _log("llm_ok", started)
        except Exception as exc:  # noqa: BLE001 - any model failure falls back to rules
            # Never silent: a warning with the reason, and the decision is marked so the owner's
            # history shows "rules_fallback" instead of "llm".
            _log("llm_fallback", started, reason=fallback_reason(exc), level=logging.WARNING)
            decision = rules.decide(ctx)
            decision.source = "rules_fallback"
    if decision is None:
        decision = rules.decide(ctx)

    # The requester can only accept what is already on the table.
    if decision.ready_for_owner:
        same = (
            ctx.current is not None
            and decision.proposal is not None
            and decision.proposal.price == ctx.current.price
            and decision.proposal.purpose == ctx.current.purpose
            and decision.proposal.days == ctx.current.days
        )
        if not same:
            decision.ready_for_owner = False

    return guardrails.enforce(decision, ctx.limits, fallback_purpose=ctx.requested_purpose, current=ctx.current)


def fallback_reason(exc: Exception) -> str:
    """A short, log-friendly reason for a model failure (no prompt or personal data)."""
    if isinstance(exc, llm.MissingApiKey):
        return "missing_api_key"
    if isinstance(exc, httpx.TimeoutException):
        return "timeout"
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return {401: "invalid_api_key", 404: "unknown_model", 429: "rate_limited"}.get(code, f"http_{code}")
    if isinstance(exc, httpx.TransportError):
        return "gateway_unreachable"
    if isinstance(exc, json.JSONDecodeError | KeyError | ValueError | TypeError | IndexError):
        return "unreadable_model_output"
    return type(exc).__name__


def _log(event: str, started: float, *, reason: str | None = None, level: int = logging.INFO) -> None:
    s = get_settings()
    fields = {"event": event, "model": s.ai_model, "ms": round((time.perf_counter() - started) * 1000)}
    if reason:
        fields["reason"] = reason
    msg = "LLM failed; negotiated with the rules engine instead" if event == "llm_fallback" else "LLM replied"
    log.log(level, msg, extra={"extra_fields": fields})
