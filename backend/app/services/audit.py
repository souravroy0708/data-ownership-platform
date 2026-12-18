"""Owner activity history (append-only)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.activity import ActivityEvent


class Ev:
    RECORD_CREATED = "record_created"
    RECORD_UPDATED = "record_updated"
    RECORD_DELETED = "record_deleted"
    FILE_ADDED = "file_added"
    SUMMARY_PUBLISHED = "summary_published"
    SUMMARY_UNPUBLISHED = "summary_unpublished"
    SUMMARY_REMOVED = "summary_removed"
    REQUEST_CREATED = "request_created"
    OFFER = "offer"
    AGENT_PROPOSAL = "agent_proposal"
    OWNER_COUNTER = "owner_counter"
    REOPENED = "reopened"
    TERMS_ACCEPTED = "terms_accepted"
    APPROVED = "approved"
    DECLINED = "declined"
    WITHDRAWN = "withdrawn"
    EXPIRED = "expired"
    ACCESS_STOPPED = "access_stopped"
    RECORD_VIEWED = "record_viewed"
    FILE_VIEWED = "file_viewed"
    ACCESS_DENIED = "access_denied"


async def log_event(
    db: AsyncSession,
    *,
    owner_id: uuid.UUID,
    actor_label: str,
    event_type: str,
    detail: str,
    actor_id: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
    record_id: uuid.UUID | None = None,
    meta: dict[str, Any] | None = None,
) -> None:
    db.add(
        ActivityEvent(
            owner_id=owner_id,
            actor_id=actor_id,
            actor_label=actor_label,
            event_type=event_type,
            detail=detail,
            request_id=request_id,
            record_id=record_id,
            meta=meta or {},
        )
    )
