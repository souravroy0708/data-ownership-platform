from fastapi import APIRouter

from app.api.v1.routes import admin, auth, market, me, vault

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(me.router)
api_router.include_router(vault.router)
api_router.include_router(market.router)
api_router.include_router(admin.router)
