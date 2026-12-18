from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.domain.catalog import Category

FieldValue = str | int | float | None


# Emptiness is checked in the service together with the fields, so all problems are reported at once.
Label = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]


class RecordIn(BaseModel):
    category: Category
    label: Label
    fields: dict[str, FieldValue] = Field(default_factory=dict)


class RecordUpdate(BaseModel):
    label: Label | None = None
    fields: dict[str, FieldValue] | None = None


class FileOut(BaseModel):
    id: uuid.UUID
    name: str
    content_type: str
    size_bytes: int
    created_at: datetime


class SummaryIn(BaseModel):
    title: str = Field(min_length=1, max_length=80)  # must be one of catalog.SUMMARY_TITLES
    country: str = Field(min_length=2, max_length=40)
    fields: dict[str, FieldValue] = Field(default_factory=dict)


class SummaryOut(BaseModel):
    id: uuid.UUID
    record_id: uuid.UUID
    category: str
    title: str
    country: str
    industry: str | None
    years: int | None
    fields: dict[str, FieldValue]
    text: str
    status: str
    published_at: datetime | None
    removed_reason: str | None


class SummaryPreview(BaseModel):
    text: str
    ok: bool
    problems: list[str]


class RecordOut(BaseModel):
    id: uuid.UUID
    category: str
    label: str
    fields: dict[str, FieldValue]
    files: list[FileOut]
    summary: SummaryOut | None
    active_access: int
    created_at: datetime
    updated_at: datetime


class RecordListItem(BaseModel):
    id: uuid.UUID
    category: str
    label: str
    file_count: int
    summary_status: str | None
    summary_text: str | None
    active_access: int
    updated_at: datetime
