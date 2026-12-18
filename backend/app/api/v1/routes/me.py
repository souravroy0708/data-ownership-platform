from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import DB, CurrentUser, Owner
from app.core.errors import ValidationFailed
from app.domain.catalog import catalog_payload
from app.models.user import OwnerLimits
from app.schemas.auth import LimitsIn, LimitsOut, UserOut, UserUpdate
from app.services.negotiation.types import money
from app.services.requests import limits_for, reprice_after_limits_change

router = APIRouter(tags=["profile"])


@router.get("/catalog")
async def catalog() -> dict:
    """Categories, fields, purposes and filter options (drives the UI forms)."""
    return catalog_payload()


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.patch("/me", response_model=UserOut)
async def update_me(data: UserUpdate, user: CurrentUser) -> UserOut:
    if data.display_name is not None:
        user.display_name = data.display_name.strip()
    if data.organisation is not None:
        user.organisation = data.organisation.strip() or None
    if data.is_owner is not None:
        user.is_owner = data.is_owner
    if data.is_requester is not None:
        user.is_requester = data.is_requester
    if not (user.is_owner or user.is_requester or user.is_admin):
        raise ValidationFailed("Keep at least one role on: data owner or requester.")
    return UserOut.model_validate(user)


@router.get("/me/limits", response_model=LimitsOut)
async def get_limits(user: Owner) -> LimitsOut:
    L = limits_for(user)
    return LimitsOut(
        min_price=float(L.min_price),
        target_price=float(L.target_price) if L.target_price is not None else None,
        allowed_purposes=list(L.allowed_purposes),
        max_days=L.max_days,
        currency=L.currency,
    )


@router.put("/me/limits", response_model=LimitsOut)
async def set_limits(data: LimitsIn, user: Owner, db: DB) -> LimitsOut:
    lim = user.limits
    if lim is None:
        lim = OwnerLimits(user_id=user.id)
        db.add(lim)
        user.limits = lim
    lim.min_price = money(data.min_price)
    lim.target_price = money(data.target_price) if data.target_price is not None else None
    lim.allowed_purposes = sorted({p.value for p in data.allowed_purposes})
    lim.max_days = data.max_days
    lim.currency = data.currency
    await db.flush()
    await reprice_after_limits_change(db, user)
    return await get_limits(user)
