"""Access requests: request, negotiate, counter-offer, approve, decline, expire, stop access."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.domain.catalog import PURPOSE_LABELS, Purpose
from app.models.request import (
    OPEN_STATUSES,
    AccessGrant,
    AccessRequest,
    MessageSender,
    NegotiationMessage,
    RequestScope,
    RequestStatus,
)
from app.models.user import User
from app.models.vault import Record, Summary, SummaryStatus
from app.schemas.market import (
    GrantOut,
    MessageOut,
    OwnerCounterIn,
    RequestCreate,
    RequestOut,
    Terms,
)
from app.services.audit import Ev, log_event
from app.services.negotiation.agent import run_agent
from app.services.negotiation.guardrails import violations
from app.services.negotiation.types import AgentDecision, Limits, NegotiationContext, Proposal, Turn, fmt, money

DEFAULT_LIMITS = Limits(
    min_price=Decimal("40.00"),
    target_price=None,
    allowed_purposes=(Purpose.research.value, Purpose.hiring.value),
    max_days=30,
    currency="GBP",
)


def now() -> datetime:
    return datetime.now(UTC)


def purpose_label(p: str | None) -> str:
    if not p:
        return "-"
    try:
        return PURPOSE_LABELS[Purpose(p)]
    except ValueError:
        return p


def limits_for(owner: User) -> Limits:
    lim = owner.limits
    if lim is None:
        return DEFAULT_LIMITS
    return Limits(
        min_price=money(lim.min_price),
        target_price=money(lim.target_price) if lim.target_price is not None else None,
        allowed_purposes=tuple(lim.allowed_purposes or ()),
        max_days=lim.max_days,
        currency=lim.currency,
    )


def _current(req: AccessRequest) -> Proposal | None:
    if req.terms_price is None or req.terms_purpose is None or req.terms_days is None:
        return None
    return Proposal(price=money(req.terms_price), purpose=req.terms_purpose, days=req.terms_days)


def _say(req: AccessRequest, sender: str, body: str, proposal: dict | None = None) -> None:
    msg = NegotiationMessage(request_id=req.id, sender=sender, body=body, proposal=proposal, created_at=now())
    req.messages.append(msg)


async def _users(db: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, User]:
    if not ids:
        return {}
    rows = await db.scalars(select(User).where(User.id.in_(ids)))
    return {u.id: u for u in rows}


# --------------------------------------------------------------------------- lifecycle


async def expire_if_due(db: AsyncSession, req: AccessRequest) -> None:
    if req.status in OPEN_STATUSES and req.expires_at <= now():
        req.status = RequestStatus.expired
        req.decided_at = now()
        _say(req, MessageSender.system, "This request expired before the owner decided.")
        await log_event(
            db,
            owner_id=req.owner_id,
            actor_label="System",
            event_type=Ev.EXPIRED,
            detail=f"Request for {req.subject} expired",
            request_id=req.id,
            record_id=req.record_id,
        )


async def sweep_expired(db: AsyncSession) -> int:
    """Expire undecided requests. Safe to run concurrently on several API instances."""
    due = (
        await db.scalars(
            select(AccessRequest)
            .where(AccessRequest.status.in_(OPEN_STATUSES), AccessRequest.expires_at <= now())
            .limit(500)
            .with_for_update(skip_locked=True)
        )
    ).all()
    for req in due:
        await expire_if_due(db, req)
    return len(due)


async def _load(db: AsyncSession, request_id: uuid.UUID, *, lock: bool = False) -> AccessRequest:
    stmt = select(AccessRequest).where(AccessRequest.id == request_id)
    if lock:
        stmt = stmt.with_for_update()
    req = await db.scalar(stmt)
    if req is None:
        raise NotFound("Request not found")
    await expire_if_due(db, req)
    return req


async def get_for_party(db: AsyncSession, user: User, request_id: uuid.UUID, *, lock: bool = False) -> AccessRequest:
    req = await _load(db, request_id, lock=lock)
    if user.id not in (req.owner_id, req.requester_id):
        raise NotFound("Request not found")
    return req


# --------------------------------------------------------------------------- requester actions


async def create_request(db: AsyncSession, requester: User, data: RequestCreate) -> AccessRequest:
    if not requester.is_requester:
        raise Forbidden("Turn on the requester role in your profile to request data.")
    summary = await db.get(Summary, data.summary_id)
    if summary is None or summary.status != SummaryStatus.published:
        raise NotFound("This summary is not available")
    owner = await db.get(User, summary.owner_id)
    if owner is None or not owner.is_active:
        raise NotFound("This summary is not available")
    if owner.id == requester.id:
        raise ValidationFailed("You cannot request your own data.")

    existing = await db.scalar(
        select(AccessRequest.id).where(
            AccessRequest.requester_id == requester.id,
            AccessRequest.summary_id == summary.id,
            AccessRequest.scope == data.scope.value,
            AccessRequest.status.in_(OPEN_STATUSES),
        )
    )
    if existing:
        raise Conflict("You already have an open request for this. Continue it from My requests.")

    scope = data.scope
    subject = {
        RequestScope.record: summary.title,
        RequestScope.category: f"All {summary.category} records",
        RequestScope.profile: "Full profile",
    }[scope]
    limits = limits_for(owner)
    req = AccessRequest(
        requester_id=requester.id,
        owner_id=owner.id,
        summary_id=summary.id,
        scope=scope.value,
        record_id=summary.record_id if scope == RequestScope.record else None,
        category=summary.category if scope != RequestScope.profile else None,
        subject=subject,
        purpose=data.purpose.value,
        purpose_note=(data.purpose_note or "").strip() or None,
        requested_days=data.requested_days,
        offered_price=money(data.offered_price) if data.offered_price is not None else None,
        currency=limits.currency,
        status=RequestStatus.negotiating,
        expires_at=now() + timedelta(days=get_settings().request_ttl_days),
        messages=[],
        grants=[],
    )
    db.add(req)
    await db.flush()

    offer_txt = f" I can offer {fmt(req.offered_price, limits.currency)}." if req.offered_price is not None else ""
    note = f" {req.purpose_note}" if req.purpose_note else ""
    _say(
        req,
        MessageSender.requester,
        f"{purpose_label(req.purpose)}, {req.requested_days} days.{offer_txt}{note}".strip(),
    )
    await log_event(
        db,
        owner_id=owner.id,
        actor_id=requester.id,
        actor_label=requester.requester_code,
        event_type=Ev.REQUEST_CREATED,
        detail=f"{requester.requester_code} asked for {subject}",
        request_id=req.id,
        record_id=req.record_id,
        meta={
            "purpose": req.purpose,
            "days": req.requested_days,
            "offer": float(req.offered_price) if req.offered_price is not None else None,
        },
    )

    await _agent_turn(db, req, owner, summary.text, message="")
    return req


async def post_message(db: AsyncSession, requester: User, req: AccessRequest, body: str) -> AccessRequest:
    if req.requester_id != requester.id:
        raise Forbidden("Only the requester can message the owner's agent")
    if req.status not in OPEN_STATUSES:
        raise ValidationFailed("This request is closed")
    if req.status == RequestStatus.awaiting_owner:
        # Agreed terms stay fixed while the owner reviews them; reopening is an explicit action.
        raise ValidationFailed(
            "You've accepted these terms and they're with the owner. Reopen the negotiation to change them."
        )
    _say(req, MessageSender.requester, body.strip())
    await log_event(
        db,
        owner_id=req.owner_id,
        actor_id=requester.id,
        actor_label=requester.requester_code,
        event_type=Ev.OFFER,
        detail=f"{requester.requester_code} replied about {req.subject}",
        request_id=req.id,
        record_id=req.record_id,
    )
    owner = await db.get(User, req.owner_id)
    summary = await db.get(Summary, req.summary_id) if req.summary_id else None
    await _agent_turn(db, req, owner, summary.text if summary else req.subject, message=body.strip())
    return req


async def accept_terms(db: AsyncSession, requester: User, req: AccessRequest) -> AccessRequest:
    if req.requester_id != requester.id:
        raise Forbidden("Only the requester can accept terms")
    if req.status != RequestStatus.negotiating:
        raise ValidationFailed("There are no terms waiting for you to accept")
    cur = _current(req)
    if cur is None:
        raise ValidationFailed("No terms have been proposed yet")
    owner = await db.get(User, req.owner_id)
    if req.terms_source != "owner" and owner is not None and violations(cur, limits_for(owner)):
        # The owner tightened their limits after the agent proposed these terms (SOW acceptance 6):
        # they can't be accepted; the agent proposes again under the current limits.
        _say(req, MessageSender.system, "The owner's limits changed, so these terms can no longer be accepted.")
        summary = await db.get(Summary, req.summary_id) if req.summary_id else None
        await _agent_turn(db, req, owner, summary.text if summary else req.subject, message="", fresh=True)
        if (now_terms := _current(req)) is not None and violations(now_terms, limits_for(owner)):
            req.terms_price = req.terms_purpose = req.terms_days = req.terms_source = None
        return req
    await _mark_ready(db, req, cur, actor=requester)
    return req


async def reprice_after_limits_change(db: AsyncSession, owner: User) -> int:
    """When the owner saves new limits, open negotiations whose agent terms no longer fit get a new
    proposal at once, so requesters never keep seeing (or acting on) terms the owner has ruled out.
    Requests already waiting for approval are left alone: the owner sees a warning there and decides."""
    L = limits_for(owner)
    reqs = (
        await db.scalars(
            select(AccessRequest)
            .where(
                AccessRequest.owner_id == owner.id,
                AccessRequest.status == RequestStatus.negotiating,
                AccessRequest.terms_source == "agent",
            )
            .limit(500)
            .with_for_update(skip_locked=True)
        )
    ).all()
    changed = 0
    for req in reqs:
        cur = _current(req)
        if cur is None or not violations(cur, L):
            continue
        _say(req, MessageSender.system, "The owner updated their limits, so the agent has made a new proposal.")
        summary = await db.get(Summary, req.summary_id) if req.summary_id else None
        await _agent_turn(db, req, owner, summary.text if summary else req.subject, message="", fresh=True)
        if (now_terms := _current(req)) is not None and violations(now_terms, L):
            req.terms_price = req.terms_purpose = req.terms_days = req.terms_source = None
        changed += 1
    return changed


async def reopen(db: AsyncSession, requester: User, req: AccessRequest) -> AccessRequest:
    """The requester takes back their acceptance to keep negotiating."""
    if req.requester_id != requester.id:
        raise Forbidden("Only the requester can reopen the negotiation")
    if req.status != RequestStatus.awaiting_owner:
        raise ValidationFailed("There is no accepted offer to reopen")
    req.status = RequestStatus.negotiating
    _say(req, MessageSender.system, "The requester reopened the negotiation.")
    await log_event(
        db,
        owner_id=req.owner_id,
        actor_id=requester.id,
        actor_label=requester.requester_code,
        event_type=Ev.REOPENED,
        detail=f"{requester.requester_code} took back their acceptance for {req.subject} to keep negotiating",
        request_id=req.id,
        record_id=req.record_id,
    )
    return req


async def withdraw(db: AsyncSession, requester: User, req: AccessRequest) -> AccessRequest:
    if req.requester_id != requester.id:
        raise Forbidden("Only the requester can withdraw")
    if req.status not in OPEN_STATUSES:
        raise ValidationFailed("This request is already closed")
    req.status = RequestStatus.withdrawn
    req.decided_at = now()
    _say(req, MessageSender.system, "The requester withdrew this request.")
    await log_event(
        db,
        owner_id=req.owner_id,
        actor_id=requester.id,
        actor_label=requester.requester_code,
        event_type=Ev.WITHDRAWN,
        detail=f"{requester.requester_code} withdrew the request for {req.subject}",
        request_id=req.id,
        record_id=req.record_id,
    )
    return req


# --------------------------------------------------------------------------- agent


async def _agent_turn(
    db: AsyncSession, req: AccessRequest, owner: User, summary_text: str, message: str, *, fresh: bool = False
) -> None:
    """One reply from the owner's agent. fresh=True ignores the terms on the table (used when they
    no longer fit the owner's limits)."""
    ctx = NegotiationContext(
        summary_text=summary_text,
        scope_label=req.subject,
        limits=limits_for(owner),
        requested_purpose=req.purpose,
        requested_days=req.requested_days,
        offered_price=money(req.offered_price) if req.offered_price is not None else None,
        current=None if fresh else _current(req),
        history=[Turn(m.sender, m.body) for m in (req.messages[:-1] if message else req.messages)],
        message=message,
    )
    decision: AgentDecision = await run_agent(ctx)
    p = decision.proposal
    _say(req, MessageSender.agent, decision.reply, p.as_dict() if p else None)
    if p is not None:
        req.terms_price, req.terms_purpose, req.terms_days = p.price, p.purpose, p.days
        req.terms_source = "agent"
        await log_event(
            db,
            owner_id=req.owner_id,
            actor_label="AI agent",
            event_type=Ev.AGENT_PROPOSAL,
            detail=f"Your agent proposed {p.days} days for {purpose_label(p.purpose).lower()} at "
            f"{fmt(p.price, req.currency)}",
            request_id=req.id,
            record_id=req.record_id,
            meta={**p.as_dict(), "source": decision.source},
        )
    if decision.ready_for_owner and p is not None:
        requester = await db.get(User, req.requester_id)
        await _mark_ready(db, req, p, actor=requester, announce=False)


async def _mark_ready(
    db: AsyncSession, req: AccessRequest, terms: Proposal, *, actor: User | None, announce: bool = True
) -> None:
    req.status = RequestStatus.awaiting_owner
    if announce:
        _say(
            req,
            MessageSender.system,
            "The requester accepted these terms. Waiting for the owner's approval.",
            terms.as_dict(),
        )
    code = actor.requester_code if actor else "Requester"
    await log_event(
        db,
        owner_id=req.owner_id,
        actor_id=actor.id if actor else None,
        actor_label=code,
        event_type=Ev.TERMS_ACCEPTED,
        detail=f"{code} accepted {terms.days} days at {fmt(terms.price, req.currency)} for {req.subject}; "
        "waiting for your approval",
        request_id=req.id,
        record_id=req.record_id,
        meta=terms.as_dict(),
    )


# --------------------------------------------------------------------------- owner actions


def _owner_check(owner: User, req: AccessRequest) -> None:
    if req.owner_id != owner.id:
        raise Forbidden("Only the owner can do this")


async def owner_counter(db: AsyncSession, owner: User, req: AccessRequest, data: OwnerCounterIn) -> AccessRequest:
    _owner_check(owner, req)
    if req.status not in OPEN_STATUSES:
        raise ValidationFailed("This request is closed")
    cur = _current(req)
    price = money(data.price) if data.price is not None else (cur.price if cur else limits_for(owner).opening_price)
    days = data.days or (cur.days if cur else req.requested_days)
    purpose = cur.purpose if cur else req.purpose
    req.terms_price, req.terms_days, req.terms_purpose = price, days, purpose
    req.terms_source = "owner"
    req.status = RequestStatus.negotiating
    text = data.message.strip() if data.message else ""
    _say(
        req,
        MessageSender.owner,
        f"{text + ' ' if text else ''}Owner's offer: {days} days for {purpose_label(purpose).lower()} at "
        f"{fmt(price, req.currency)}.",
        {"price": float(price), "purpose": purpose, "days": days},
    )
    await log_event(
        db,
        owner_id=owner.id,
        actor_id=owner.id,
        actor_label="You",
        event_type=Ev.OWNER_COUNTER,
        detail=f"You countered with {days} days at {fmt(price, req.currency)}",
        request_id=req.id,
        record_id=req.record_id,
    )
    return req


async def _records_for_scope(db: AsyncSession, req: AccessRequest) -> Sequence[Record]:
    stmt = select(Record).where(Record.owner_id == req.owner_id)
    if req.scope == RequestScope.record:
        if req.record_id is None:
            return []
        stmt = stmt.where(Record.id == req.record_id)
    elif req.scope == RequestScope.category:
        stmt = stmt.where(Record.category == req.category)
    return (await db.scalars(stmt)).all()


async def approve(db: AsyncSession, owner: User, req: AccessRequest) -> AccessRequest:
    _owner_check(owner, req)
    if req.status not in OPEN_STATUSES:
        raise ValidationFailed("This request can no longer be approved")
    terms = _current(req)
    if terms is None:
        raise ValidationFailed("There are no terms to approve yet")
    records = await _records_for_scope(db, req)
    if not records:
        raise ValidationFailed("The records in this request no longer exist")

    expires = now() + timedelta(days=terms.days)
    for record in records:
        req.grants.append(
            AccessGrant(
                request_id=req.id,
                requester_id=req.requester_id,
                owner_id=owner.id,
                record_id=record.id,
                subject=(record.summary.title if record.summary else f"{record.category.capitalize()} record"),
                expires_at=expires,
                created_at=now(),
            )
        )
    req.status = RequestStatus.approved
    req.decided_at = now()
    req.access_expires_at = expires
    _say(
        req,
        MessageSender.system,
        f"The owner approved access to {req.subject} until {expires:%d %b %Y}.",
        terms.as_dict(),
    )
    requester = await db.get(User, req.requester_id)
    await log_event(
        db,
        owner_id=owner.id,
        actor_id=owner.id,
        actor_label="You",
        event_type=Ev.APPROVED,
        detail=f"You approved {requester.requester_code if requester else 'requester'} for "
        f"{req.subject} ({terms.days} days, {fmt(terms.price, req.currency)} recorded only)",
        request_id=req.id,
        record_id=req.record_id,
        meta={**terms.as_dict(), "records": len(records)},
    )
    return req


async def decline(db: AsyncSession, owner: User, req: AccessRequest, reason: str | None) -> AccessRequest:
    _owner_check(owner, req)
    if req.status not in OPEN_STATUSES:
        raise ValidationFailed("This request is already closed")
    req.status = RequestStatus.declined
    req.decided_at = now()
    _say(req, MessageSender.system, "The owner declined this request." + (f" Reason: {reason}" if reason else ""))
    await log_event(
        db,
        owner_id=owner.id,
        actor_id=owner.id,
        actor_label="You",
        event_type=Ev.DECLINED,
        detail=f"You declined the request for {req.subject}",
        request_id=req.id,
        record_id=req.record_id,
    )
    return req


async def stop_grant(db: AsyncSession, owner: User, grant_id: uuid.UUID) -> AccessGrant:
    grant = await db.scalar(select(AccessGrant).where(AccessGrant.id == grant_id).with_for_update())
    if grant is None or grant.owner_id != owner.id:
        raise NotFound("Access not found")
    if grant.revoked_at is None:
        grant.revoked_at = now()
        requester = await db.get(User, grant.requester_id)
        await log_event(
            db,
            owner_id=owner.id,
            actor_id=owner.id,
            actor_label="You",
            event_type=Ev.ACCESS_STOPPED,
            detail=f"You stopped {requester.requester_code if requester else 'requester'}'s access to {grant.subject}",
            request_id=grant.request_id,
            record_id=grant.record_id,
        )
        await db.flush()
        req = await db.get(AccessRequest, grant.request_id)
        if req and all(g.revoked_at is not None for g in req.grants):
            req.status = RequestStatus.revoked
            _say(req, MessageSender.system, "The owner stopped access.")
    return grant


async def stop_request(db: AsyncSession, owner: User, req: AccessRequest) -> AccessRequest:
    _owner_check(owner, req)
    if req.status == RequestStatus.revoked:
        return req  # already stopped: a repeat is harmless
    if req.status != RequestStatus.approved:
        hint = " Decline it instead." if req.status in OPEN_STATUSES else ""
        raise ValidationFailed(f"Access to this request was never approved, so there is nothing to stop.{hint}")
    await db.execute(
        update(AccessGrant)
        .where(AccessGrant.request_id == req.id, AccessGrant.revoked_at.is_(None))
        .values(revoked_at=now())
    )
    for g in req.grants:
        if g.revoked_at is None:
            g.revoked_at = now()
    if req.status == RequestStatus.approved:
        req.status = RequestStatus.revoked
        _say(req, MessageSender.system, "The owner stopped access.")
        await log_event(
            db,
            owner_id=owner.id,
            actor_id=owner.id,
            actor_label="You",
            event_type=Ev.ACCESS_STOPPED,
            detail=f"You stopped all access for {req.subject}",
            request_id=req.id,
            record_id=req.record_id,
        )
    return req


# --------------------------------------------------------------------------- read models


async def list_requests(
    db: AsyncSession, user: User, *, role: str, status: str | None = None, limit: int = 100
) -> list[RequestOut]:
    col = AccessRequest.owner_id if role == "owner" else AccessRequest.requester_id
    stmt = select(AccessRequest).where(col == user.id)
    if status:
        stmt = stmt.where(AccessRequest.status.in_(status.split(",")))
    reqs = (await db.scalars(stmt.order_by(AccessRequest.updated_at.desc()).limit(limit))).all()
    for r in reqs:
        await expire_if_due(db, r)
    users = await _users(db, {r.owner_id for r in reqs} | {r.requester_id for r in reqs})
    return [to_out(r, users, viewer=user, with_messages=False) for r in reqs]


async def request_out(db: AsyncSession, req: AccessRequest, viewer: User) -> RequestOut:
    users = await _users(db, {req.owner_id, req.requester_id})
    return to_out(req, users, viewer=viewer, with_messages=True)


def grant_out(g: AccessGrant, users: dict[uuid.UUID, User], ts: datetime | None = None) -> GrantOut:
    ts = ts or now()
    req_user, own_user = users.get(g.requester_id), users.get(g.owner_id)
    return GrantOut(
        id=g.id,
        request_id=g.request_id,
        record_id=g.record_id,
        subject=g.subject,
        requester_code=req_user.requester_code if req_user else "-",
        requester_org=req_user.organisation if req_user else None,
        owner_code=own_user.owner_code if own_user else "-",
        expires_at=g.expires_at,
        revoked_at=g.revoked_at,
        active=g.is_active(ts),
        created_at=g.created_at,
    )


def limit_warnings(req: AccessRequest, owner: User | None) -> list[str]:
    """Tell the owner when terms on the table no longer fit their current limits."""
    cur = _current(req)
    if owner is None or cur is None or req.status not in OPEN_STATUSES:
        return []
    L = limits_for(owner)
    out = []
    if cur.price < L.min_price:
        out.append(f"Below your current minimum price ({fmt(L.min_price, L.currency)}).")
    if cur.purpose not in L.allowed_purposes:
        out.append(f"{purpose_label(cur.purpose)} is no longer one of your allowed purposes.")
    if cur.days > L.max_days:
        out.append(f"Longer than your current maximum ({L.max_days} days).")
    if out and req.terms_source == "owner":
        out.append("You set these terms yourself in a counter-offer.")
    return out


def to_out(req: AccessRequest, users: dict[uuid.UUID, User], *, viewer: User, with_messages: bool) -> RequestOut:
    owner, requester = users.get(req.owner_id), users.get(req.requester_id)
    is_owner_view = viewer.id == req.owner_id
    return RequestOut(
        id=req.id,
        scope=req.scope,
        subject=req.subject,
        category=req.category,
        purpose=req.purpose,
        purpose_note=req.purpose_note,
        requested_days=req.requested_days,
        offered_price=float(req.offered_price) if req.offered_price is not None else None,
        terms=Terms(
            price=float(req.terms_price) if req.terms_price is not None else None,
            purpose=req.terms_purpose,
            days=req.terms_days,
        ),
        currency=req.currency,
        status=req.status,
        owner_code=owner.owner_code if owner else "-",
        requester_code=requester.requester_code if requester else "-",
        requester_org=requester.organisation if requester else None,
        created_at=req.created_at,
        updated_at=max([req.updated_at, *(m.created_at for m in req.messages)]),
        expires_at=req.expires_at,
        decided_at=req.decided_at,
        access_expires_at=req.access_expires_at,
        can_accept_terms=(
            not is_owner_view and req.status == RequestStatus.negotiating and req.terms_price is not None
        ),
        limit_warnings=limit_warnings(req, owner) if is_owner_view else [],
        messages=[
            MessageOut(id=m.id, sender=m.sender, body=m.body, proposal=m.proposal, created_at=m.created_at)
            for m in req.messages
        ]
        if with_messages
        else [],
        grants=[grant_out(g, users) for g in req.grants],
    )
