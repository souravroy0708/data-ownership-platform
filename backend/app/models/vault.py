from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, Timestamps, UUIDPk


class Record(UUIDPk, Timestamps, Base):
    """An owner's private record. Everything except category is encrypted."""

    __tablename__ = "records"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    category: Mapped[str] = mapped_column(String(32), index=True)
    wrapped_key: Mapped[bytes] = mapped_column(LargeBinary)
    key_id: Mapped[str] = mapped_column(String(128))
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)  # label + fields (JSON), AES-256-GCM
    version: Mapped[int] = mapped_column(Integer, default=1)

    files: Mapped[list[RecordFile]] = relationship(
        back_populates="record", cascade="all, delete-orphan", lazy="selectin"
    )
    summary: Mapped[Summary | None] = relationship(
        back_populates="record", uselist=False, cascade="all, delete-orphan", lazy="selectin"
    )


class RecordFile(UUIDPk, Base):
    __tablename__ = "record_files"

    record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("records.id", ondelete="CASCADE"), index=True
    )
    storage_key: Mapped[str] = mapped_column(String(255), unique=True)
    name_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)  # original filename, encrypted
    content_type: Mapped[str] = mapped_column(String(127))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    record: Mapped[Record] = relationship(back_populates="files")


class SummaryStatus(StrEnum):
    draft = "draft"
    published = "published"
    removed = "removed"  # removed by an admin


class Summary(UUIDPk, Timestamps, Base):
    """Owner-approved public metadata. Never contains the data itself."""

    __tablename__ = "summaries"

    record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("records.id", ondelete="CASCADE"), unique=True
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    category: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(80))
    country: Mapped[str] = mapped_column(String(40))
    industry: Mapped[str | None] = mapped_column(String(40))
    years: Mapped[int | None] = mapped_column(Integer)
    fields: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    text: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(16), default=SummaryStatus.draft)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    removed_reason: Mapped[str | None] = mapped_column(Text)

    search_vector: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
            "setweight(to_tsvector('english', coalesce(text, '')), 'B') || "
            "setweight(to_tsvector('english', coalesce(industry, '') || ' ' || coalesce(country, '') "
            "|| ' ' || category), 'C')",
            persisted=True,
        ),
    )

    record: Mapped[Record] = relationship(back_populates="summary")

    __table_args__ = (
        Index("ix_summaries_search_vector", "search_vector", postgresql_using="gin"),
        Index("ix_summaries_status_category", "status", "category"),
        Index("ix_summaries_country", "country"),
        Index("ix_summaries_industry", "industry"),
    )
