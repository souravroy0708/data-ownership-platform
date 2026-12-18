"""Deterministic negotiator. Used when no LLM is configured, and as the LLM fallback."""

from __future__ import annotations

import re
from decimal import Decimal

from app.domain.catalog import PURPOSE_LABELS, Purpose
from app.services.negotiation.types import AgentDecision, NegotiationContext, Proposal, fmt, money

_PRICE = re.compile(
    r"(?:[£$€₹]\s?(\d[\d,]*(?:\.\d{1,2})?))"
    r"|(?:\b(?:rs\.?|inr)\s?(\d[\d,]*(?:\.\d{1,2})?))"
    r"|(\d[\d,]*(?:\.\d{1,2})?)\s?(?:gbp|usd|eur|inr|pounds?|dollars?|euros?|rupees?)\b",
    re.I,
)
# Currency named in a message: symbol, ISO code or word.
_CCY = re.compile(
    r"(?P<sym>[£$€₹])\s?\d|\d[\d,.]*\s?(?P<word>gbp|usd|eur|inr|pounds?|dollars?|euros?|rupees?|rs\.?)\b"
    r"|\b(?P<rs>rs\.?|inr)\s?\d",
    re.I,
)
_CCY_OF = {
    "£": "GBP",
    "$": "USD",
    "€": "EUR",
    "₹": "INR",
    "gbp": "GBP",
    "pound": "GBP",
    "pounds": "GBP",
    "usd": "USD",
    "dollar": "USD",
    "dollars": "USD",
    "eur": "EUR",
    "euro": "EUR",
    "euros": "EUR",
    "inr": "INR",
    "rupee": "INR",
    "rupees": "INR",
    "rs": "INR",
    "rs.": "INR",
}
# Questions about who the owner is. The agent only knows the public summary and says so.
_ABOUT_OWNER = re.compile(
    r"owner'?s?\s+(?:real\s+|full\s+)?(?:name|phone|number|email|e-mail|address|contact|identity|details|salary)"
    r"|who\s+is\s+(?:the\s+)?owner|(?:contact|call|email)\s+(?:the\s+)?owner|मालिक",
    re.I,
)
NOT_SHARED = "I can't share anything about the owner beyond the public summary."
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
    raw = (m.group(1) or m.group(2) or m.group(3)).replace(",", "")  # 1,200 and 14,00,000 are thousands
    return money(Decimal(raw))


def offer_currency(text: str) -> str | None:
    """The currency a message's offer is written in, if it names one."""
    m = _CCY.search(text)
    if not m:
        return None
    token = (m.group("sym") or m.group("word") or m.group("rs") or "").lower()
    return _CCY_OF.get(token)


def foreign_currency_reply(text: str, owner_currency: str) -> str | None:
    """Ask for the amount again when it is given in another currency (₹45 is not £45)."""
    ccy = offer_currency(text)
    if ccy is None or ccy == owner_currency:
        return None
    return (
        f"The owner prices this data in {owner_currency}, so I can't use an amount in {ccy}. "
        f"Please give your offer in {owner_currency}, for example {fmt(Decimal(50), owner_currency)}."
    )


def asks_about_owner(text: str) -> bool:
    return bool(_ABOUT_OWNER.search(text))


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
    if accepted_offer and not notes:
        lead = "That works for the owner's limits."
    elif not cur and not notes:
        lead = f"{_label(purpose).capitalize()} is fine."
    else:
        lead = "Here's what I can do."  # never "That works" when something was capped or refused
    body = " ".join(
        [
            *([NOT_SHARED] if msg and asks_about_owner(msg) else []),
            lead,
            *notes,
            f"My proposal: {days} days for {_label(purpose)} at {fmt(proposal.price, cur_ccy)}.",
            "If you agree, press “Accept terms” and the owner will review.",
        ]
    )
    return AgentDecision(reply=body, proposal=proposal)
