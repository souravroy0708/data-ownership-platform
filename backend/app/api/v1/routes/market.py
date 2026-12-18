"""Search, requests and negotiation, access and history."""

from __future__ import annotations

import uuid
from urllib.parse import quote

from fastapi import APIRouter, Header, Query
from fastapi.responses import Response
from sqlalchemy import select

from app.api.deps import DB, CurrentUser, Owner, Requester
from app.models.activity import ActivityEvent
from app.schemas.common import Page
from app.schemas.market import (
    ActivityOut,
    DecisionIn,
    GrantOut,
    MessageIn,
    OwnerCounterIn,
    OwnerOverview,
    RecordView,
    RequestCreate,
    RequestOut,
    SearchResult,
)
from app.services import access as access_svc
from app.services import idempotency as idem
from app.services import requests as req_svc
from app.services.search import search_summaries

router = APIRouter()


# ---------------------------------------------------------------- search


@router.get("/search", response_model=Page[SearchResult], tags=["search"])
async def search(
    user: Requester,
    db: DB,
    q: str | None = Query(default=None, max_length=200),
    category: str | None = None,
    country: str | None = None,
    industry: str | None = None,
    min_years: int | None = Query(default=None, ge=0, le=60),
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=20, ge=1, le=50),
) -> Page[SearchResult]:
    return await search_summaries(
        db,
        q=q,
        category=category,
        country=country,
        industry=industry,
        min_years=min_years,
        exclude_owner_id=user.id,
        page=page,
        page_size=page_size,
    )


# ---------------------------------------------------------------- requests (requester side)


@router.post("/requests", response_model=RequestOut, status_code=201, tags=["requests"])
async def create_request(
    data: RequestCreate,
    user: Requester,
    db: DB,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> RequestOut:
    if (existing := await idem.claim(db, user, idempotency_key, "request")) is not None:
        return await req_svc.request_out(db, await req_svc.get_for_party(db, user, existing), user)
    req = await req_svc.create_request(db, user, data)
    await db.flush()
    await idem.remember(db, user, idempotency_key, req.id)
    return await req_svc.request_out(db, req, user)


@router.get("/requests/outgoing", response_model=list[RequestOut], tags=["requests"])
async def my_outgoing(user: Requester, db: DB, status: str | None = None) -> list[RequestOut]:
    return await req_svc.list_requests(db, user, role="requester", status=status)


@router.post("/requests/{request_id}/messages", response_model=RequestOut, tags=["requests"])
async def send_message(request_id: uuid.UUID, data: MessageIn, user: Requester, db: DB) -> RequestOut:
    req = await req_svc.get_for_party(db, user, request_id, lock=True)
    await req_svc.post_message(db, user, req, data.body)
    await db.flush()
    return await req_svc.request_out(db, req, user)


@router.post("/requests/{request_id}/accept", response_model=RequestOut, tags=["requests"])
async def accept_terms(request_id: uuid.UUID, user: Requester, db: DB) -> RequestOut:
    req = await req_svc.get_for_party(db, user, request_id, lock=True)
    await req_svc.accept_terms(db, user, req)
    await db.flush()
    return await req_svc.request_out(db, req, user)


@router.post("/requests/{request_id}/reopen", response_model=RequestOut, tags=["requests"])
async def reopen(request_id: uuid.UUID, user: Requester, db: DB) -> RequestOut:
    req = await req_svc.get_for_party(db, user, request_id, lock=True)
    await req_svc.reopen(db, user, req)
    await db.flush()
    return await req_svc.request_out(db, req, user)


@router.post("/requests/{request_id}/withdraw", response_model=RequestOut, tags=["requests"])
async def withdraw(request_id: uuid.UUID, user: Requester, db: DB) -> RequestOut:
    req = await req_svc.get_for_party(db, user, request_id, lock=True)
    await req_svc.withdraw(db, user, req)
    await db.flush()
    return await req_svc.request_out(db, req, user)


# ---------------------------------------------------------------- requests (owner side)


@router.get("/requests/incoming", response_model=list[RequestOut], tags=["requests"])
async def my_incoming(user: Owner, db: DB, status: str | None = None) -> list[RequestOut]:
    return await req_svc.list_requests(db, user, role="owner", status=status)


@router.get("/requests/{request_id}", response_model=RequestOut, tags=["requests"])
async def get_request(request_id: uuid.UUID, user: CurrentUser, db: DB) -> RequestOut:
    req = await req_svc.get_for_party(db, user, request_id)
    return await req_svc.request_out(db, req, user)


@router.post("/requests/{request_id}/counter", response_model=RequestOut, tags=["requests"])
async def counter(request_id: uuid.UUID, data: OwnerCounterIn, user: Owner, db: DB) -> RequestOut:
    req = await req_svc.get_for_party(db, user, request_id, lock=True)
    await req_svc.owner_counter(db, user, req, data)
    await db.flush()
    return await req_svc.request_out(db, req, user)


@router.post("/requests/{request_id}/approve", response_model=RequestOut, tags=["requests"])
async def approve(request_id: uuid.UUID, user: Owner, db: DB) -> RequestOut:
    req = await req_svc.get_for_party(db, user, request_id, lock=True)
    await req_svc.approve(db, user, req)
    await db.flush()
    return await req_svc.request_out(db, req, user)


@router.post("/requests/{request_id}/decline", response_model=RequestOut, tags=["requests"])
async def decline(request_id: uuid.UUID, data: DecisionIn, user: Owner, db: DB) -> RequestOut:
    req = await req_svc.get_for_party(db, user, request_id, lock=True)
    await req_svc.decline(db, user, req, data.reason)
    await db.flush()
    return await req_svc.request_out(db, req, user)


@router.post("/requests/{request_id}/stop", response_model=RequestOut, tags=["requests"])
async def stop_request(request_id: uuid.UUID, user: Owner, db: DB) -> RequestOut:
    req = await req_svc.get_for_party(db, user, request_id, lock=True)
    await req_svc.stop_request(db, user, req)
    await db.flush()
    return await req_svc.request_out(db, req, user)


# ---------------------------------------------------------------- access


@router.get("/access/granted", response_model=list[GrantOut], tags=["access"])
async def granted_to_me(user: Requester, db: DB) -> list[GrantOut]:
    return await access_svc.list_grants(db, user, role="requester")


@router.get("/access/records/{record_id}", response_model=RecordView, tags=["access"])
async def open_record(record_id: uuid.UUID, user: Requester, db: DB) -> RecordView:
    return await access_svc.view_record(db, user, record_id)


@router.get("/access/records/{record_id}/files/{file_id}", tags=["access"])
async def open_file(record_id: uuid.UUID, file_id: uuid.UUID, user: Requester, db: DB) -> Response:
    name, ctype, data = await access_svc.view_file(db, user, record_id, file_id)
    return Response(
        data,
        media_type=ctype,
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "no-store, private",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/access/current", response_model=list[GrantOut], tags=["access"])
async def who_has_access(user: Owner, db: DB, active_only: bool = True) -> list[GrantOut]:
    return await access_svc.list_grants(db, user, role="owner", active_only=active_only)


@router.post("/access/grants/{grant_id}/stop", response_model=GrantOut, tags=["access"])
async def stop_access(grant_id: uuid.UUID, user: Owner, db: DB) -> GrantOut:
    grant = await req_svc.stop_grant(db, user, grant_id)
    users = await req_svc._users(db, {grant.owner_id, grant.requester_id})
    return req_svc.grant_out(grant, users)


# ---------------------------------------------------------------- history


@router.get("/history", response_model=Page[ActivityOut], tags=["history"])
async def history(
    user: Owner,
    db: DB,
    event_type: str | None = None,
    request_id: uuid.UUID | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
) -> Page[ActivityOut]:
    from sqlalchemy import func

    stmt = select(ActivityEvent).where(ActivityEvent.owner_id == user.id)
    if event_type:
        stmt = stmt.where(ActivityEvent.event_type.in_(event_type.split(",")))
    if request_id:
        stmt = stmt.where(ActivityEvent.request_id == request_id)
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = (
        await db.scalars(stmt.order_by(ActivityEvent.created_at.desc()).limit(page_size).offset((page - 1) * page_size))
    ).all()
    return Page(
        items=[
            ActivityOut(
                id=e.id,
                actor_label=e.actor_label,
                event_type=e.event_type,
                detail=e.detail,
                request_id=e.request_id,
                record_id=e.record_id,
                created_at=e.created_at,
            )
            for e in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/overview", response_model=OwnerOverview, tags=["history"])
async def owner_overview(user: Owner, db: DB) -> OwnerOverview:
    """Numbers for the owner's dashboard strip."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import func

    from app.models.request import AccessGrant, AccessRequest
    from app.models.vault import Record, Summary, SummaryStatus

    now = datetime.now(UTC)

    async def count(stmt) -> int:
        return await db.scalar(stmt) or 0

    return OwnerOverview(
        records=await count(select(func.count(Record.id)).where(Record.owner_id == user.id)),
        published=await count(
            select(func.count(Summary.id)).where(Summary.owner_id == user.id, Summary.status == SummaryStatus.published)
        ),
        awaiting_approval=await count(
            select(func.count(AccessRequest.id)).where(
                AccessRequest.owner_id == user.id, AccessRequest.status == "awaiting_owner"
            )
        ),
        negotiating=await count(
            select(func.count(AccessRequest.id)).where(
                AccessRequest.owner_id == user.id, AccessRequest.status == "negotiating"
            )
        ),
        active_access=await count(
            select(func.count(AccessGrant.id)).where(
                AccessGrant.owner_id == user.id, AccessGrant.revoked_at.is_(None), AccessGrant.expires_at > now
            )
        ),
        views_7d=await count(
            select(func.count(ActivityEvent.id)).where(
                ActivityEvent.owner_id == user.id,
                ActivityEvent.event_type.in_(["record_viewed", "file_viewed"]),
                ActivityEvent.created_at > now - timedelta(days=7),
            )
        ),
    )
