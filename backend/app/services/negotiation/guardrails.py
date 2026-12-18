"""Ordinary program code that checks every agent proposal against the owner's limits.

Whatever the language model says (or is tricked into saying), a proposal outside the
limits never reaches the terms table. SOW acceptance criterion 6.
"""

from __future__ import annotations

from app.services.negotiation.types import AgentDecision, Limits, Proposal, fmt, money


def violations(p: Proposal, limits: Limits) -> list[str]:
    out = []
    if p.purpose not in limits.allowed_purposes:
        out.append("purpose_not_allowed")
    if p.price < limits.min_price:
        out.append("price_below_minimum")
    if p.days < 1 or p.days > limits.max_days:
        out.append("duration_out_of_range")
    return out


def enforce(
    decision: AgentDecision, limits: Limits, fallback_purpose: str | None, current: Proposal | None = None
) -> AgentDecision:
    p = decision.proposal
    if p is None:
        return decision
    problems = violations(p, limits)
    if not problems:
        p.price = money(p.price)
        return decision

    # Repair into the nearest proposal that respects the limits, and replace the reply so
    # nothing the model wrote can promise terms the owner did not allow.
    purpose = p.purpose if p.purpose in limits.allowed_purposes else fallback_purpose
    if purpose not in limits.allowed_purposes:
        allowed = ", ".join(x.replace("_", " ") for x in limits.allowed_purposes)
        return AgentDecision(
            reply=f"I can't agree to that use of the data. The owner only allows: {allowed}.",
            proposal=None,
            source="guardrail",
        )
    if current is not None and not violations(current, limits):
        fixed = current  # keep the valid terms already on the table
    else:
        fixed = Proposal(
            price=max(money(p.price), limits.opening_price if "price_below_minimum" in problems else limits.min_price),
            purpose=purpose,
            days=min(max(p.days, 1), limits.max_days),
        )
    return AgentDecision(
        reply=(
            "I can only offer terms inside the owner's limits. "
            f"My offer is {fixed.days} days for {fixed.purpose.replace('_', ' ')} at "
            f"{fmt(fixed.price, limits.currency)}."
        ),
        proposal=fixed,
        ready_for_owner=False,
        source="guardrail",
    )
