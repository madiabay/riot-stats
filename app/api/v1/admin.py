"""Operator endpoint: trigger a refresh for a known player."""

from __future__ import annotations

import logging

from fastapi import APIRouter, BackgroundTasks, HTTPException, status

from app.api.deps import IngestionDep
from app.db import get_session_factory
from app.repositories.players import get_player_by_puuid
from app.services.ingestion import IngestionService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"])


async def _do_refresh(
    ingestion: IngestionService, puuid: str, *, refresh_profile: bool = True,
) -> None:
    """Background worker — runs the Riot calls outside the request lifecycle."""

    try:
        report = await ingestion.refresh_player(puuid, refresh_profile=refresh_profile)
        logger.info("refresh puuid=%s report=%s", puuid, report)
    except Exception:
        logger.exception("refresh failed puuid=%s", puuid)


@router.post(
    "/players/{puuid}/refresh",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Schedule a fresh pull from Riot for one player (profile + ranked + matches).",
    description=(
        "Returns 202 immediately. The actual Riot calls run as a FastAPI "
        "background task so the request handler never blocks on the upstream. "
        "Progress is logged to the API container."
    ),
)
async def refresh_player(
    puuid: str,
    ingestion: IngestionDep,
    background: BackgroundTasks,
) -> dict[str, str]:
    factory = get_session_factory()
    async with factory() as session:
        player = await get_player_by_puuid(session, puuid)
    if player is None:
        raise HTTPException(
            status_code=404,
            detail="Unknown player. Resolve them first via GET /players/by-riot-id?sync=true",
        )

    background.add_task(_do_refresh, ingestion, puuid)
    return {"status": "scheduled", "puuid": puuid}
