"""Deterministic negotiator. Used when no LLM is configured, and as the LLM fallback."""

from __future__ import annotations

import re
from decimal import Decimal

from app.domain.catalog import PURPOSE_LABELS, Purpose
from app.services.negotiation.types import AgentDecision, NegotiationContext, Proposal, fmt, money

_PRICE = re.compile(
    r"(?:[£$€₹]\s?(\d+(?:[.,]\d{1,2})?))|(\d+(?:[.,]\d{1,2})?)\s?(?:gbp|usd|eur|inr|pounds?|dollars?|euros?)",
    re.I,
)
_DAYS = re.compile(r"(\d{1,3})\s*(day|days|week|weeks|month|months)\b", re.I)
_ACCEPT = re.compile(r"\b(works|deal|agreed?|accept(ed)?|ok(ay)?|fine|sounds good|let'?s do it|yes)\b", re.I)
_PURPOSE_WORDS = {
    Purpose.research: ("research", "study", "analysis", "academic", "survey"),
    Purpose.hiring: ("hiring", "recruit", "candidate", "employment", "background check", "job"),
    Purpose.lending: ("loan", "lending", "credit", "mortgage", "underwrit"),
    Purpose.insurance: ("insurance", "insurer", "premium", "policy"),
    Purpose.ai_training: ("ai training", "train a model", "training data", "model training", "fine-tun"),
    Purpose.marketing: ("marketing", "advert", "campaign", "promotion"),
}


def parse_price(text: str) -> Decimal | None:
    m = _PRICE.search(text)
    if not m:
        return None
    raw = (m.group(1) or m.group(2)).replace(",", ".")
    return money(Decimal(raw))


def parse_days(text: str) -> int | None:
    m = _DAYS.search(text)
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2).lower()
    if unit.startswith("week"):
        n *= 7
    elif unit.startswith("month"):
        n *= 30
    return n


def parse_purpose(text: str) -> str | None:
    t = text.lower()
    for purpose, words in _PURPOSE_WORDS.items():
        if any(w in t for w in words):
            return purpose.value
    return None


def _label(purpose: str) -> str:
    try:
        return PURPOSE_LABELS[Purpose(purpose)].lower()
    except ValueError:
        return purpose


def decide(ctx: NegotiationContext) -> AgentDecision:
    L = ctx.limits
    cur = ctx.current
    msg = ctx.message.strip()
    cur_ccy = L.currency

    offer = parse_price(msg) if msg else ctx.offered_price
    days = parse_days(msg) if msg else None
    purpose = (parse_purpose(msg) if msg else None) or (cur.purpose if cur else ctx.requested_purpose)
    days = days or (cur.days if cur else ctx.requested_days)

    # Requester agrees to the proposal already on the table.
    if (
        msg
        and cur
        and offer is None
        and _ACCEPT.search(msg)
        and parse_days(msg) in (None, cur.days)
        and parse_purpose(msg) in (None, cur.purpose)
    ):
        return AgentDecision(
            reply=(
                f"Thank you. I've passed these terms to the owner: {cur.days} days for "
                f"{_label(cur.purpose)} at {fmt(cur.price, cur_ccy)}. The owner makes the final decision."
            ),
            proposal=cur,
            ready_for_owner=True,
        )

    if purpose not in L.allowed_purposes:
        allowed = ", ".join(_label(p) for p in L.allowed_purposes)
        return AgentDecision(
            reply=f"Sorry, the owner doesn't share this data for {_label(purpose)}. Allowed uses: {allowed}.",
            proposal=None,
        )

    notes: list[str] = []
    if days > L.max_days:
        notes.append(f"The longest access is {L.max_days} days.")
        days = L.max_days

    ask = cur.price if cur else L.opening_price  # current asking price
    if offer is None:
        price = ask
    elif offer >= ask:
        price = offer
    elif offer >= L.min_price:
        midpoint = money((offer + ask) / 2).to_integral_value()
        price = max(L.min_price, money(midpoint))
        if price - offer <= max(Decimal("1"), ask * Decimal("0.05")):
            price = offer  # close enough: accept their number
    else:
        price = ask
        notes.append("That price is lower than the owner accepts.")

    proposal = Proposal(price=money(price), purpose=purpose, days=days)
    accepted_offer = offer is not None and price == offer
    lead = (
        "That works for the owner's limits."
        if accepted_offer
        else (f"{_label(purpose).capitalize()} is fine." if not cur else "Here's what I can do.")
    )
    body = " ".join(
        [
            lead,
            *notes,
            f"My proposal: {days} days for {_label(purpose)} at {fmt(proposal.price, cur_ccy)}.",
            "If you agree, press “Accept terms” and the owner will review.",
        ]
    )
    return AgentDecision(reply=body, proposal=proposal)
