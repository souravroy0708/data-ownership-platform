from __future__ import annotations

import uuid
from datetime import UTC, datetime

import jwt
from fastapi import APIRouter, Request, Response
from sqlalchemy import select

from app.api.deps import DB, CurrentUser
from app.core.config import get_settings
from app.core.errors import Conflict, Forbidden, Unauthorized
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.models.user import User
from app.schemas.auth import LoginIn, RegisterIn, TokenOut, UserOut
from app.schemas.common import Message
from app.services.codes import unique_code

router = APIRouter(prefix="/auth", tags=["auth"])

# Equalises login timing for unknown emails.
_DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")


def _issue(response: Response, user: User) -> TokenOut:
    s = get_settings()
    refresh = create_token(user.id, user.token_version, "refresh")
    response.set_cookie(
        s.refresh_cookie_name,
        refresh,
        max_age=s.refresh_token_days * 86400,
        httponly=True,
        secure=s.cookie_secure,
        samesite="strict",
        path=f"{s.api_prefix}/auth",
    )
    return TokenOut(
        access_token=create_token(user.id, user.token_version, "access"),
        expires_in=s.access_token_minutes * 60,
        user=UserOut.model_validate(user),
    )


@router.post("/register", response_model=TokenOut, status_code=201)
async def register(data: RegisterIn, response: Response, db: DB) -> TokenOut:
    email = data.email.lower()
    if await db.scalar(select(User.id).where(User.email == email)):
        raise Conflict("An account with this email already exists")
    user = User(
        email=email,
        password_hash=hash_password(data.password),
        display_name=data.display_name.strip(),
        organisation=(data.organisation or "").strip() or None,
        is_owner=data.as_owner,
        is_requester=data.as_requester,
        owner_code=await unique_code(db, "P"),
        requester_code=await unique_code(db, "R"),
        last_login_at=datetime.now(UTC),
        limits=None,
    )
    db.add(user)
    await db.flush()
    return _issue(response, user)


@router.post("/login", response_model=TokenOut)
async def login(data: LoginIn, response: Response, db: DB) -> TokenOut:
    user = await db.scalar(select(User).where(User.email == data.email.lower()))
    if user is None:
        verify_password(data.password, _DUMMY_HASH)
        raise Unauthorized("Email or password is incorrect")
    if not verify_password(data.password, user.password_hash):
        raise Unauthorized("Email or password is incorrect")
    if not user.is_active:
        raise Forbidden("This account is blocked. Contact support.", code="blocked")
    user.last_login_at = datetime.now(UTC)
    return _issue(response, user)


@router.post("/refresh", response_model=TokenOut)
async def refresh(request: Request, response: Response, db: DB) -> TokenOut:
    token = request.cookies.get(get_settings().refresh_cookie_name)
    if not token:
        raise Unauthorized("Sign in to continue")
    try:
        payload = decode_token(token, "refresh")
        user = await db.get(User, uuid.UUID(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise Unauthorized("Sign in to continue")
    if user is None or user.token_version != payload.get("tv") or not user.is_active:
        raise Unauthorized("Sign in to continue")
    return _issue(response, user)


@router.post("/logout", response_model=Message)
async def logout(response: Response) -> Message:
    s = get_settings()
    response.delete_cookie(s.refresh_cookie_name, path=f"{s.api_prefix}/auth")
    return Message(message="Signed out")


@router.post("/logout-all", response_model=Message)
async def logout_all(user: CurrentUser, response: Response) -> Message:
    user.token_version += 1  # invalidates every issued token
    s = get_settings()
    response.delete_cookie(s.refresh_cookie_name, path=f"{s.api_prefix}/auth")
    return Message(message="Signed out on all devices")
