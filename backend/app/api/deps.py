from __future__ import annotations

import uuid
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Forbidden, Unauthorized
from app.core.security import decode_token
from app.db.session import get_db
from app.models.user import User

bearer = HTTPBearer(auto_error=False)
# scope="function": the commit finishes before the response is sent, so the next request always sees it.
DB = Annotated[AsyncSession, Depends(get_db, scope="function")]


async def current_user(db: DB, creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> User:
    if creds is None:
        raise Unauthorized("Sign in to continue")
    try:
        payload = decode_token(creds.credentials, "access")
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise Unauthorized("Your session has expired. Sign in again.")
    user = await db.get(User, user_id)
    if user is None or user.token_version != payload.get("tv"):
        raise Unauthorized("Your session has expired. Sign in again.")
    if not user.is_active:
        raise Forbidden("This account is blocked.", code="blocked")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


async def owner_user(user: CurrentUser) -> User:
    if not user.is_owner:
        raise Forbidden("Turn on the owner role in your profile to use the vault.")
    return user


async def requester_user(user: CurrentUser) -> User:
    if not user.is_requester:
        raise Forbidden("Turn on the requester role in your profile to search and request data.")
    return user


async def admin_user(user: CurrentUser) -> User:
    if not user.is_admin:
        raise Forbidden("Administrators only")
    return user


Owner = Annotated[User, Depends(owner_user)]
Requester = Annotated[User, Depends(requester_user)]
Admin = Annotated[User, Depends(admin_user)]
