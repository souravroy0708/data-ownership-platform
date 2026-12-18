"""Idempotent creates. The browser sends a random Idempotency-Key per form; the server claims it in
the same transaction as the insert. A second POST with the same key (double tap, laggy device,
network retry) waits on the unique index, then gets the resource the first call created."""

from __future__ import annotations

import re
import uuid

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, ValidationFailed
from app.models.idempotency import IdempotencyKey
from app.models.user import User

_VALID = re.compile(r"^[A-Za-z0-9_\-]{8,80}$")


async def claim(db: AsyncSession, user: User, key: str | None, scope: str) -> uuid.UUID | None:
    """Return None if this call should create the resource, or the id created by an earlier call."""
    if key is None:
        return None
    if not _VALID.match(key):
        raise ValidationFailed("Invalid Idempotency-Key header")
    inserted = await db.scalar(
        insert(IdempotencyKey)
        .values(user_id=user.id, key=key, scope=scope)
        .on_conflict_do_nothing(index_elements=["user_id", "key"])
        .returning(IdempotencyKey.key)
    )
    if inserted:
        return None
    row = await db.scalar(select(IdempotencyKey).where(IdempotencyKey.user_id == user.id, IdempotencyKey.key == key))
    if row is None or row.scope != scope:
        raise Conflict("This Idempotency-Key was already used for something else")
    if row.resource_id is None:
        raise Conflict("This request is already being processed")
    return row.resource_id


async def remember(db: AsyncSession, user: User, key: str | None, resource_id: uuid.UUID) -> None:
    if key is not None:
        await db.execute(
            update(IdempotencyKey)
            .where(IdempotencyKey.user_id == user.id, IdempotencyKey.key == key)
            .values(resource_id=resource_id)
        )
