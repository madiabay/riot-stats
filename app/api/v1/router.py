"""v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1 import admin, matches, players

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(players.router)
api_router.include_router(matches.router)
api_router.include_router(admin.router)
