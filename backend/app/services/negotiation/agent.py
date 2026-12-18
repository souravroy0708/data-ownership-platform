"""The owner's negotiation agent: LLM (optional) + rules fallback + code guardrails."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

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
    if s.ai_provider == "litellm" or _llm_override is not None:
        try:
            decision = await (_llm_override or llm.decide)(ctx)
        except Exception:  # noqa: BLE001 - any model failure falls back to rules
            log.exception("LLM negotiation failed; using rules engine")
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
