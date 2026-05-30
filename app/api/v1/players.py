"""Public player endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, status

from app.api.deps import IngestionDep, SessionDep
from app.api.v1.admin import _do_refresh
from app.core.exceptions import PlayerNotFoundError
from app.repositories.players import get_player_by_puuid, get_player_by_riot_id
from app.riot.exceptions import RiotAuthError
from app.schemas import LeagueEntryOut, PlayerOut, PlayerSummaryOut

router = APIRouter(prefix="/players", tags=["players"])


@router.get(
    "/by-riot-id",
    response_model=PlayerSummaryOut,
    summary="Find a player by Riot ID (game_name#tag_line).",
    description=(
        "Returns the locally cached player. If `sync=true` (default) and the "
        "player is not stored yet, the service first resolves them through "
        "Riot account-v1 and persists the base profile, then schedules a "
        "full refresh (ranked + matches) as a background task. The handler "
        "itself never blocks on Riot beyond the single account-v1 call needed "
        "to obtain the PUUID."
    ),
)
async def find_by_riot_id(
    session: SessionDep,
    ingestion: IngestionDep,
    background: BackgroundTasks,
    game_name: Annotated[str, Query(min_length=1, max_length=64)],
    tag_line: Annotated[str, Query(min_length=1, max_length=16)],
    platform: Annotated[str | None, Query(description="Platform override, e.g. euw1")] = None,
    sync: Annotated[bool, Query(description="Resolve via Riot if missing locally")] = True,
) -> PlayerSummaryOut:
    player = await get_player_by_riot_id(session, game_name, tag_line)
    if player is None and sync:
        try:
            puuid = await ingestion.resolve_and_upsert_player(
                game_name, tag_line, platform=platform,
            )
        except PlayerNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e)) from e
        except RiotAuthError as e:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Riot API auth error: {e}",
            ) from e
        # Profile was just pulled fresh by resolve_and_upsert_player — only
        # the heavy ranked + matches pull is deferred to the background.
        background.add_task(_do_refresh, ingestion, puuid, refresh_profile=False)
        player = await get_player_by_puuid(session, puuid)

    if player is None:
        raise HTTPException(status_code=404, detail="Player not found")

    return PlayerSummaryOut.model_validate(player)


@router.get(
    "/{puuid}",
    response_model=PlayerOut,
    summary="Full profile (stored) + ranked snapshot.",
)
async def get_player(puuid: str, session: SessionDep) -> PlayerOut:
    player = await get_player_by_puuid(session, puuid)
    if player is None:
        raise HTTPException(status_code=404, detail="Player not found")

    return PlayerOut(
        puuid=player.puuid,
        game_name=player.game_name,
        tag_line=player.tag_line,
        platform=player.platform,
        region=player.region,
        profile_icon_id=player.profile_icon_id,
        summoner_level=player.summoner_level,
        last_refreshed_at=player.last_refreshed_at,
        league_entries=[LeagueEntryOut.model_validate(e) for e in player.league_entries],
    )
