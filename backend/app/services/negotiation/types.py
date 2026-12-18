from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

SYMBOLS = {"GBP": "£", "USD": "$", "EUR": "€", "INR": "₹"}


def fmt(amount: Decimal | float, currency: str) -> str:
    """Human price, e.g. £45 or £45.50."""
    d = money(amount)
    num = f"{d:,.0f}" if d == d.to_integral_value() else f"{d:,.2f}"
    sym = SYMBOLS.get(currency)
    return f"{sym}{num}" if sym else f"{currency} {num}"


def money(x: float | Decimal | int) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Limits:
    min_price: Decimal
    target_price: Decimal | None
    allowed_purposes: tuple[str, ...]
    max_days: int
    currency: str

    @property
    def opening_price(self) -> Decimal:
        if self.target_price is not None and self.target_price >= self.min_price:
            return money(self.target_price)
        return money((self.min_price * Decimal("1.25")).to_integral_value(rounding=ROUND_HALF_UP))


@dataclass
class Proposal:
    price: Decimal
    purpose: str
    days: int

    def as_dict(self) -> dict:
        return {"price": float(self.price), "purpose": self.purpose, "days": self.days}


@dataclass
class Turn:
    sender: str  # requester | agent | owner | system
    body: str


@dataclass
class NegotiationContext:
    summary_text: str  # public summary only; the agent never sees private data
    scope_label: str
    limits: Limits
    requested_purpose: str
    requested_days: int
    offered_price: Decimal | None
    current: Proposal | None  # terms currently on the table
    history: list[Turn] = field(default_factory=list)
    message: str = ""  # latest requester message ("" for the opening turn)


@dataclass
class AgentDecision:
    reply: str
    proposal: Proposal | None
    ready_for_owner: bool = False  # requester accepted the proposal on the table
    source: str = "rules"  # rules | llm | guardrail
