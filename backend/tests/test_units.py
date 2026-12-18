from decimal import Decimal

import pytest
from cryptography.exceptions import InvalidTag

from app.core import crypto
from app.services.negotiation import guardrails, rules
from app.services.negotiation.types import AgentDecision, Limits, NegotiationContext, Proposal
from app.services.privacy import find_problems

LIMITS = Limits(
    min_price=Decimal("40"),
    target_price=Decimal("50"),
    allowed_purposes=("research", "hiring"),
    max_days=30,
    currency="GBP",
)


def test_record_keys_are_unique_and_bound_to_record():
    dek1, w1 = crypto.new_record_key("rec-1")
    dek2, _ = crypto.new_record_key("rec-2")
    assert dek1 != dek2
    assert crypto.unwrap_record_key("rec-1", w1.wrapped, w1.key_id) == dek1
    with pytest.raises(InvalidTag):
        crypto.unwrap_record_key("rec-2", w1.wrapped, w1.key_id)  # wrapped key moved to another record

    blob = crypto.encrypt_json(dek1, {"a": "secret"}, "record:rec-1")
    assert b"secret" not in blob
    assert crypto.decrypt_json(dek1, blob, "record:rec-1") == {"a": "secret"}
    with pytest.raises(InvalidTag):
        crypto.decrypt_json(dek2, blob, "record:rec-1")  # another record's key
    with pytest.raises(InvalidTag):
        crypto.decrypt_json(dek1, blob, "record:rec-2")  # ciphertext copied to another row


@pytest.mark.parametrize(
    "text",
    [
        "Salary history, contact me at bob@mail.com",
        "Salary history £54,000",
        "Earned 54000 GBP",
        "Account 12345678",
        "Call +44 7700 900123",
        "Alice Smithson's salary",
        "See https://example.com",
    ],
)
def test_summary_privacy_rejects(text):
    assert find_problems(text, "Alice Smithson")


@pytest.mark.parametrize(
    "text",
    [
        "Salary history, 5 years, software industry, UK",
        "Degree certificates, master, computer science, India",
        "Work experience 2019-2024, senior level, UK",
    ],
)
def test_summary_privacy_accepts(text):
    assert find_problems(text, "Alice Smithson") == []


def _ctx(message="", current=None, offer=None, purpose="research", days=60):
    return NegotiationContext(
        summary_text="Salary history, 5 years",
        scope_label="Salary history",
        limits=LIMITS,
        requested_purpose=purpose,
        requested_days=days,
        offered_price=offer,
        current=current,
        message=message,
    )


def test_rules_opening_caps_days_and_never_goes_below_minimum():
    d = rules.decide(_ctx(offer=Decimal("30")))
    assert d.proposal.days == 30
    assert d.proposal.price >= LIMITS.min_price
    assert "30 days" in d.reply


def test_rules_meets_in_the_middle_and_accepts():
    d = rules.decide(_ctx(message="I can do £44", current=Proposal(Decimal("50"), "research", 30)))
    assert LIMITS.min_price <= d.proposal.price <= Decimal("50")
    d2 = rules.decide(_ctx(message="Deal, that works", current=d.proposal))
    assert d2.ready_for_owner and d2.proposal == d.proposal


def test_rules_refuses_disallowed_purpose():
    d = rules.decide(_ctx(purpose="marketing"))
    assert d.proposal is None
    assert "research" in d.reply


def test_guardrail_repairs_any_out_of_limit_proposal():
    bad = AgentDecision(
        reply="Sure, £1 for marketing for a year!",
        proposal=Proposal(Decimal("1"), "hiring", 365),
        ready_for_owner=True,
        source="llm",
    )
    fixed = guardrails.enforce(bad, LIMITS, fallback_purpose="research")
    assert fixed.proposal.price >= LIMITS.min_price
    assert fixed.proposal.days <= LIMITS.max_days
    assert fixed.ready_for_owner is False
    assert "£1" not in fixed.reply
