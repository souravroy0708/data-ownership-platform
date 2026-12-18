"""Pseudonymous public codes (P-4821 for owners, R-209 for requesters)."""

from __future__ import annotations

import secrets

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


async def unique_code(db: AsyncSession, prefix: str) -> str:
    column = User.owner_code if prefix == "P" else User.requester_code
    for digits in (4, 4, 5, 5, 6, 6, 7):
        code = f"{prefix}-{secrets.randbelow(9 * 10 ** (digits - 1)) + 10 ** (digits - 1)}"
        exists = await db.scalar(select(User.id).where(column == code))
        if not exists:
            return code
    return f"{prefix}-{secrets.token_hex(5).upper()}"
