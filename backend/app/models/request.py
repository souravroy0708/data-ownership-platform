from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, Timestamps, UUIDPk, utcnow


class RequestScope(StrEnum):
    record = "record"
    category = "category"
    profile = "profile"


class RequestStatus(StrEnum):
    negotiating = "negotiating"
    awaiting_owner = "awaiting_owner"
    approved = "approved"
    declined = "declined"
    expired = "expired"
    withdrawn = "withdrawn"
    revoked = "revoked"


OPEN_STATUSES = (RequestStatus.negotiating, RequestStatus.awaiting_owner)


class AccessRequest(UUIDPk, Timestamps, Base):
    __tablename__ = "access_requests"

    requester_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    summary_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("summaries.id", ondelete="SET NULL")
    )
    scope: Mapped[str] = mapped_column(String(16))
    record_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("records.id", ondelete="SET NULL")
    )
    category: Mapped[str | None] = mapped_column(String(32))
    subject: Mapped[str] = mapped_column(String(160))  # public label, e.g. "Salary history, 5 years"

    # What the requester asked for
    purpose: Mapped[str] = mapped_column(String(32))
    purpose_note: Mapped[str | None] = mapped_column(Text)
    requested_days: Mapped[int] = mapped_column(Integer)
    offered_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))

    # Current terms on the table (agent proposal or requester-accepted)
    terms_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    terms_purpose: Mapped[str | None] = mapped_column(String(32))
    terms_days: Mapped[int | None] = mapped_column(Integer)
    # Who put the current terms on the table. Agent terms must still fit the owner's limits when
    # accepted; terms the owner set in a counter-offer are the owner's own choice.
    terms_source: Mapped[str | None] = mapped_column(String(16))
    currency: Mapped[str] = mapped_column(String(3), default="GBP")

    status: Mapped[str] = mapped_column(String(20), default=RequestStatus.negotiating, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # undecided requests lapse
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    access_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    messages: Mapped[list[NegotiationMessage]] = relationship(
        back_populates="request",
        cascade="all, delete-orphan",
        order_by="NegotiationMessage.created_at",
        lazy="selectin",
    )
    grants: Mapped[list[AccessGrant]] = relationship(
        back_populates="request", cascade="all, delete-orphan", lazy="selectin"
    )

    __table_args__ = (Index("ix_access_requests_owner_status", "owner_id", "status"),)


class MessageSender(StrEnum):
    requester = "requester"
    agent = "agent"
    owner = "owner"
    system = "system"


class NegotiationMessage(UUIDPk, Base):
    __tablename__ = "negotiation_messages"

    request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("access_requests.id", ondelete="CASCADE"), index=True
    )
    sender: Mapped[str] = mapped_column(String(16))
    body: Mapped[str] = mapped_column(Text)
    proposal: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    request: Mapped[AccessRequest] = relationship(back_populates="messages")


class AccessGrant(UUIDPk, Base):
    """Permission for one requester to view one record until ``expires_at``.

    Grants are per record, so approving one record never opens another.
    """

    __tablename__ = "access_grants"

    request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("access_requests.id", ondelete="CASCADE"), index=True
    )
    requester_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    record_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("records.id", ondelete="CASCADE"))
    subject: Mapped[str] = mapped_column(String(160))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    request: Mapped[AccessRequest] = relationship(back_populates="grants")

    __table_args__ = (
        UniqueConstraint("request_id", "record_id", name="uq_access_grants_request_record"),
        Index("ix_access_grants_requester_record", "requester_id", "record_id"),
        Index("ix_access_grants_owner", "owner_id"),
    )

    def is_active(self, now: datetime) -> bool:
        return self.revoked_at is None and self.expires_at > now
