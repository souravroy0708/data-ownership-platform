"""FastAPI application entry point."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from sqlalchemy import select

from app.api.v1.router import api_router
from app.api.v1.routes import health
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.keystore import get_key_store
from app.core.logging import RequestLogMiddleware, configure_logging
from app.core.security import hash_password
from app.db.session import dispose_engine, session_factory
from app.models.user import User
from app.services.codes import unique_code
from app.services.requests import sweep_expired
from app.services.storage import S3Storage, get_storage

log = logging.getLogger("app")


async def _bootstrap_admin() -> None:
    s = get_settings()
    if not (s.bootstrap_admin_email and s.bootstrap_admin_password):
        return
    async with session_factory()() as db:
        email = s.bootstrap_admin_email.lower()
        user = await db.scalar(select(User).where(User.email == email))
        if user is None:
            db.add(
                User(
                    email=email,
                    password_hash=hash_password(s.bootstrap_admin_password),
                    display_name="Administrator",
                    is_owner=False,
                    is_requester=False,
                    is_admin=True,
                    owner_code=await unique_code(db, "P"),
                    requester_code=await unique_code(db, "R"),
                    limits=None,
                )
            )
            log.info("bootstrap admin created", extra={"extra_fields": {"email": email}})
        elif not user.is_admin:
            user.is_admin = True
        await db.commit()


async def _expiry_loop(interval: int) -> None:
    while True:
        try:
            async with session_factory()() as db:
                n = await sweep_expired(db)
                await db.commit()
                if n:
                    log.info("expired requests", extra={"extra_fields": {"count": n}})
        except Exception:
            log.exception("expiry sweep failed")
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    s = get_settings()
    configure_logging(s.log_level)
    get_key_store()  # fail fast if the master key is missing or invalid
    storage = get_storage()
    if isinstance(storage, S3Storage):
        with contextlib.suppress(Exception):
            await storage.ensure_bucket()
    await _bootstrap_admin()
    task = None
    if s.environment != "test":
        task = asyncio.create_task(_expiry_loop(s.expiry_sweep_seconds))
    ai = {"ai": s.ai_provider}
    if s.ai_provider == "litellm":
        ai |= {"model": s.litellm_model, "gateway": s.litellm_base_url}
    elif s.ai_provider == "anthropic":
        ai |= {"model": s.anthropic_model, "api_key_set": bool(s.anthropic_api_key)}
    log.info("started", extra={"extra_fields": {"env": s.environment, **ai}})
    yield
    if task:
        task.cancel()
    await dispose_engine()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title=s.app_name,
        version="1.0.0",
        description="Phase 1 API: encrypted vault, public summaries, search, negotiation, approval and access.",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "Idempotency-Key"],
    )
    app.add_middleware(RequestLogMiddleware)
    register_error_handlers(app)
    app.include_router(health.router, prefix="/api")
    app.include_router(api_router, prefix=s.api_prefix)
    return app


app = create_app()
