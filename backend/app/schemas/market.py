"""Search, requests, negotiation, access and history schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.domain.catalog import Purpose
from app.models.request import RequestScope
from app.schemas.vault import FieldValue, FileOut


class SearchResult(BaseModel):
    summary_id: uuid.UUID
    profile_code: str
    category: str
    title: str
    text: str
    country: str
    industry: str | None
    years: int | None
    self_declared: bool = True
    published_at: datetime | None


class Terms(BaseModel):
    price: float | None
    purpose: str | None
    days: int | None


class RequestCreate(BaseModel):
    summary_id: uuid.UUID
    scope: RequestScope = RequestScope.record
    purpose: Purpose
    purpose_note: str | None = Field(default=None, max_length=1000)
    requested_days: int = Field(ge=1, le=365)
    offered_price: float | None = Field(default=None, ge=0, le=1_000_000)


class MessageIn(BaseModel):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class MessageOut(BaseModel):
    id: uuid.UUID
    sender: str
    body: str
    proposal: dict[str, Any] | None
    created_at: datetime


class GrantOut(BaseModel):
    id: uuid.UUID
    request_id: uuid.UUID
    record_id: uuid.UUID
    subject: str
    requester_code: str
    requester_org: str | None
    owner_code: str
    expires_at: datetime
    revoked_at: datetime | None
    active: bool
    created_at: datetime


class RequestOut(BaseModel):
    id: uuid.UUID
    scope: str
    subject: str
    category: str | None
    purpose: str
    purpose_note: str | None
    requested_days: int
    offered_price: float | None
    terms: Terms
    currency: str
    status: str
    owner_code: str
    requester_code: str
    requester_org: str | None
    created_at: datetime
    updated_at: datetime
    expires_at: datetime
    decided_at: datetime | None
    access_expires_at: datetime | None
    can_accept_terms: bool
    limit_warnings: list[str] = []  # owner view: terms that no longer fit the owner's current limits
    messages: list[MessageOut] = []
    grants: list[GrantOut] = []


class DecisionIn(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class RecordView(BaseModel):
    """What a requester sees on screen while a grant is active."""

    grant_id: uuid.UUID
    record_id: uuid.UUID
    owner_code: str
    category: str
    label: str
    fields: dict[str, FieldValue]
    files: list[FileOut]
    self_declared: bool = True
    expires_at: datetime
    watermark: str
    viewer_code: str = ""
    viewed_at: datetime | None = None  # the browser shows this in the viewer's local time


class ActivityOut(BaseModel):
    id: uuid.UUID
    actor_label: str
    event_type: str
    detail: str
    request_id: uuid.UUID | None
    record_id: uuid.UUID | None
    created_at: datetime


class AdminUserOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    organisation: str | None
    is_owner: bool
    is_requester: bool
    is_admin: bool
    is_active: bool
    owner_code: str
    requester_code: str
    created_at: datetime
    last_login_at: datetime | None


class AdminSummaryOut(BaseModel):
    id: uuid.UUID
    profile_code: str
    category: str
    title: str
    text: str
    status: str
    published_at: datetime | None
    removed_reason: str | None


class RemoveSummaryIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class BlockIn(BaseModel):
    blocked: bool


class OwnerCounterIn(BaseModel):
    price: float | None = Field(default=None, ge=0)
    days: int | None = Field(default=None, ge=1, le=365)
    message: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _something(self) -> OwnerCounterIn:
        if self.price is None and self.days is None:
            raise ValueError("Give a price or a number of days")
        return self


class Stats(BaseModel):
    users: int
    owners: int
    requesters: int
    records: int
    published_summaries: int
    open_requests: int
    active_grants: int


class OwnerOverview(BaseModel):
    records: int
    published: int
    awaiting_approval: int
    negotiating: int
    active_access: int
    views_7d: int
