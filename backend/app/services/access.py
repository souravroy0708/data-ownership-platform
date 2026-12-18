"""Requester access to approved records. Checked on every single read."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Forbidden
from app.models.request import AccessGrant
from app.models.user import User
from app.models.vault import Record
from app.schemas.market import GrantOut, RecordView
from app.services import vault as vault_svc
from app.services.audit import Ev, log_event
from app.services.requests import _users, grant_out

NO_ACCESS = "You don't have active access to this record."


async def _active_grant(db: AsyncSession, requester: User, record_id: uuid.UUID) -> AccessGrant:
    now = datetime.now(UTC)
    grant = await db.scalar(
        select(AccessGrant)
        .where(
            AccessGrant.requester_id == requester.id,
            AccessGrant.record_id == record_id,
            AccessGrant.revoked_at.is_(None),
            AccessGrant.expires_at > now,
        )
        .order_by(AccessGrant.expires_at.desc())
        .limit(1)
    )
    if grant is None:
        # Record the failed attempt in the owner's history only when the requester once had access
        # (expired or stopped). Unknown ids get the same answer, so nothing leaks.
        old = await db.scalar(
            select(AccessGrant)
            .where(AccessGrant.requester_id == requester.id, AccessGrant.record_id == record_id)
            .limit(1)
        )
        if old is not None:
            await log_event(
                db,
                owner_id=old.owner_id,
                actor_id=requester.id,
                actor_label=requester.requester_code,
                event_type=Ev.ACCESS_DENIED,
                detail=f"{requester.requester_code} tried to open {old.subject} after access ended",
                request_id=old.request_id,
                record_id=record_id,
            )
            await db.commit()
        raise Forbidden(NO_ACCESS, code="no_access")
    return grant


async def view_record(db: AsyncSession, requester: User, record_id: uuid.UUID) -> RecordView:
    grant = await _active_grant(db, requester, record_id)
    record = await db.get(Record, record_id)
    if record is None:
        raise Forbidden(NO_ACCESS, code="no_access")
    owner = await db.get(User, record.owner_id)
    dek = vault_svc.record_key(record)
    data = vault_svc.decrypt_record(record, dek)
    await log_event(
        db,
        owner_id=record.owner_id,
        actor_id=requester.id,
        actor_label=requester.requester_code,
        event_type=Ev.RECORD_VIEWED,
        detail=f"{requester.requester_code} viewed {grant.subject}",
        request_id=grant.request_id,
        record_id=record.id,
    )
    return RecordView(
        grant_id=grant.id,
        record_id=record.id,
        owner_code=owner.owner_code if owner else "-",
        category=record.category,
        label=grant.subject,  # the requester sees the public title, not the owner's private label
        fields=data.get("fields", {}),
        files=[vault_svc.file_out(f, dek) for f in record.files],
        expires_at=grant.expires_at,
        watermark=f"Viewed by {requester.requester_code} · {datetime.now(UTC):%d %b %Y %H:%M} UTC · self-declared",
        viewer_code=requester.requester_code,
        viewed_at=datetime.now(UTC),
    )


async def view_file(
    db: AsyncSession, requester: User, record_id: uuid.UUID, file_id: uuid.UUID
) -> tuple[str, str, bytes]:
    grant = await _active_grant(db, requester, record_id)
    record = await db.get(Record, record_id)
    if record is None:
        raise Forbidden(NO_ACCESS, code="no_access")
    name, ctype, data = await vault_svc.read_file(record, file_id)
    await log_event(
        db,
        owner_id=record.owner_id,
        actor_id=requester.id,
        actor_label=requester.requester_code,
        event_type=Ev.FILE_VIEWED,
        detail=f"{requester.requester_code} opened a file in {grant.subject}",
        request_id=grant.request_id,
        record_id=record.id,
    )
    return name, ctype, data


async def list_grants(db: AsyncSession, user: User, *, role: str, active_only: bool = False) -> list[GrantOut]:
    col = AccessGrant.owner_id if role == "owner" else AccessGrant.requester_id
    stmt = select(AccessGrant).where(col == user.id)
    if active_only:
        stmt = stmt.where(AccessGrant.revoked_at.is_(None), AccessGrant.expires_at > datetime.now(UTC))
    grants = (await db.scalars(stmt.order_by(AccessGrant.created_at.desc()).limit(200))).all()
    users = await _users(db, {g.owner_id for g in grants} | {g.requester_id for g in grants})
    return [grant_out(g, users) for g in grants]
