"""Privacy rules for public summaries (SOW section 7).

Names, contact details, account numbers and exact amounts are not allowed.
"""

from __future__ import annotations

import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_URL = re.compile(r"(https?://|www\.)\S+", re.I)
_PHONE = re.compile(r"(\+?\d[\d\s().-]{7,}\d)")
_LONG_DIGITS = re.compile(r"\d{5,}")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{10,30}\b")
_MONEY = re.compile(
    r"([£$€₹]\s?\d)|(\d[\d,.]*\s?(k|m|gbp|usd|eur|inr|pounds?|dollars?|euros?|rupees?|lakh|crore)\b)",
    re.I,
)


def find_problems(text: str, owner_name: str | None = None) -> list[str]:
    problems: list[str] = []
    if _EMAIL.search(text):
        problems.append("Email addresses are not allowed in a summary.")
    if _URL.search(text):
        problems.append("Links are not allowed in a summary.")
    if _IBAN.search(text) or _LONG_DIGITS.search(text):
        problems.append("Account or ID numbers are not allowed in a summary.")
    elif any(sum(ch.isdigit() for ch in m.group(0)) >= 9 for m in _PHONE.finditer(text)):
        problems.append("Phone numbers are not allowed in a summary.")
    if _MONEY.search(text):
        problems.append("Exact amounts are not allowed in a summary.")
    if owner_name:
        lowered = text.lower()
        for part in re.split(r"\s+", owner_name.strip()):
            if len(part) >= 3 and re.search(rf"\b{re.escape(part.lower())}\b", lowered):
                problems.append("Your name must not appear in a summary.")
                break
    return problems
