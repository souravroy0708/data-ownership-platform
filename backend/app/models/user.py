from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, Timestamps, UUIDPk


class User(UUIDPk, Timestamps, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(120))
    organisation: Mapped[str | None] = mapped_column(String(160))  # e.g. "research company"

    is_owner: Mapped[bool] = mapped_column(Boolean, default=True)
    is_requester: Mapped[bool] = mapped_column(Boolean, default=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # Pseudonymous public codes: requesters only ever see P-codes, owners see R-codes.
    owner_code: Mapped[str] = mapped_column(String(16), unique=True)
    requester_code: Mapped[str] = mapped_column(String(16), unique=True)

    token_version: Mapped[int] = mapped_column(Integer, default=0)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    limits: Mapped[OwnerLimits | None] = relationship(back_populates="user", uselist=False, lazy="selectin")


class OwnerLimits(Base):
    """Limits the owner's AI agent must stay inside."""

    __tablename__ = "owner_limits"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    min_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("40"))
    target_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    allowed_purposes: Mapped[list[str]] = mapped_column(ARRAY(String(32)), default=list)
    max_days: Mapped[int] = mapped_column(Integer, default=30)
    currency: Mapped[str] = mapped_column(String(3), default="GBP")

    user: Mapped[User] = relationship(back_populates="limits")
