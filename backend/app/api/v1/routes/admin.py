from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Query
from sqlalchemy import func, or_, select

from app.api.deps import DB, Admin
from app.core.errors import NotFound, ValidationFailed
from app.models.request import OPEN_STATUSES, AccessGrant, AccessRequest
from app.models.user import User
from app.models.vault import Record, Summary, SummaryStatus
from app.schemas.common import Page
from app.schemas.market import AdminSummaryOut, AdminUserOut, BlockIn, RemoveSummaryIn, Stats
from app.services.audit import Ev, log_event

router = APIRouter(prefix="/admin", tags=["admin"])


def _user_out(u: User) -> AdminUserOut:
    return AdminUserOut(
        id=u.id,
        email=u.email,
        display_name=u.display_name,
        organisation=u.organisation,
        is_owner=u.is_owner,
        is_requester=u.is_requester,
        is_admin=u.is_admin,
        is_active=u.is_active,
        owner_code=u.owner_code,
        requester_code=u.requester_code,
        created_at=u.created_at,
        last_login_at=u.last_login_at,
    )


@router.get("/stats", response_model=Stats)
async def stats(_: Admin, db: DB) -> Stats:
    now = datetime.now(UTC)
    return Stats(
        users=await db.scalar(select(func.count(User.id))) or 0,
        owners=await db.scalar(select(func.count(User.id)).where(User.is_owner)) or 0,
        requesters=await db.scalar(select(func.count(User.id)).where(User.is_requester)) or 0,
        records=await db.scalar(select(func.count(Record.id))) or 0,
        published_summaries=await db.scalar(
            select(func.count(Summary.id)).where(Summary.status == SummaryStatus.published)
        )
        or 0,
        open_requests=await db.scalar(
            select(func.count(AccessRequest.id)).where(AccessRequest.status.in_(OPEN_STATUSES))
        )
        or 0,
        active_grants=await db.scalar(
            select(func.count(AccessGrant.id)).where(AccessGrant.revoked_at.is_(None), AccessGrant.expires_at > now)
        )
        or 0,
    )


@router.get("/users", response_model=Page[AdminUserOut])
async def list_users(
    _: Admin,
    db: DB,
    q: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> Page[AdminUserOut]:
    stmt = select(User)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                User.email.ilike(like),
                User.display_name.ilike(like),
                User.owner_code.ilike(like),
                User.requester_code.ilike(like),
            )
        )
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    users = (
        await db.scalars(stmt.order_by(User.created_at.desc()).limit(page_size).offset((page - 1) * page_size))
    ).all()
    return Page(items=[_user_out(u) for u in users], total=total, page=page, page_size=page_size)


@router.post("/users/{user_id}/block", response_model=AdminUserOut)
async def block_user(user_id: uuid.UUID, data: BlockIn, admin: Admin, db: DB) -> AdminUserOut:
    user = await db.get(User, user_id)
    if user is None:
        raise NotFound("User not found")
    if user.id == admin.id:
        raise ValidationFailed("You cannot block yourself")
    user.is_active = not data.blocked
    if data.blocked:
        user.token_version += 1  # sign the user out everywhere
    return _user_out(user)


@router.get("/summaries", response_model=Page[AdminSummaryOut])
async def list_summaries(
    _: Admin,
    db: DB,
    status: str | None = None,
    q: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> Page[AdminSummaryOut]:
    stmt = select(Summary, User.owner_code).join(User, User.id == Summary.owner_id)
    if status:
        stmt = stmt.where(Summary.status == status)
    else:
        stmt = stmt.where(Summary.status != SummaryStatus.draft)
    if q:
        stmt = stmt.where(Summary.text.ilike(f"%{q.strip()}%"))
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = (
        await db.execute(stmt.order_by(Summary.updated_at.desc()).limit(page_size).offset((page - 1) * page_size))
    ).all()
    return Page(
        items=[
            AdminSummaryOut(
                id=s.id,
                profile_code=code,
                category=s.category,
                title=s.title,
                text=s.text,
                status=s.status,
                published_at=s.published_at,
                removed_reason=s.removed_reason,
            )
            for s, code in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/summaries/{summary_id}/remove", response_model=AdminSummaryOut)
async def remove_summary(summary_id: uuid.UUID, data: RemoveSummaryIn, _: Admin, db: DB) -> AdminSummaryOut:
    s = await db.get(Summary, summary_id)
    if s is None:
        raise NotFound("Summary not found")
    s.status = SummaryStatus.removed
    s.removed_reason = data.reason
    s.published_at = None
    await log_event(
        db,
        owner_id=s.owner_id,
        actor_label="Admin",
        event_type=Ev.SUMMARY_REMOVED,
        detail=f"An administrator removed “{s.text}”: {data.reason}",
        record_id=s.record_id,
    )
    owner = await db.get(User, s.owner_id)
    return AdminSummaryOut(
        id=s.id,
        profile_code=owner.owner_code if owner else "-",
        category=s.category,
        title=s.title,
        text=s.text,
        status=s.status,
        published_at=s.published_at,
        removed_reason=s.removed_reason,
    )


@router.post("/summaries/{summary_id}/restore", response_model=AdminSummaryOut)
async def restore_summary(summary_id: uuid.UUID, _: Admin, db: DB) -> AdminSummaryOut:
    s = await db.get(Summary, summary_id)
    if s is None:
        raise NotFound("Summary not found")
    if s.status == SummaryStatus.removed:
        s.status = SummaryStatus.draft  # the owner must publish again
        s.removed_reason = None
    owner = await db.get(User, s.owner_id)
    return AdminSummaryOut(
        id=s.id,
        profile_code=owner.owner_code if owner else "-",
        category=s.category,
        title=s.title,
        text=s.text,
        status=s.status,
        published_at=s.published_at,
        removed_reason=s.removed_reason,
    )
