"""Match listing and champion aggregates."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.api.deps import SessionDep
from app.repositories.matches import list_matches_for_puuid
from app.repositories.players import get_player_by_puuid
from app.repositories.stats import champion_aggregates_for_puuid
from app.schemas import ChampionAggregateOut, MatchListOut, MatchOut

router = APIRouter(prefix="/players/{puuid}", tags=["matches"])


@router.get(
    "/matches",
    response_model=MatchListOut,
    summary="Latest matches for a player (newest first).",
)
async def latest_matches(
    puuid: str,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    queue_id: Annotated[int | None, Query(description="Filter by Riot queueId, e.g. 420 SoloQ")] = None,
) -> MatchListOut:
    rows = await list_matches_for_puuid(
        session, puuid, limit=limit, offset=offset, queue_id=queue_id,
    )
    items: list[MatchOut] = []
    for match, participant in rows:
        items.append(
            MatchOut(
                match_id=match.match_id,
                queue_id=match.queue_id,
                game_mode=match.game_mode,
                patch=match.patch,
                platform=match.platform,
                region=match.region,
                game_creation=match.game_creation,
                game_duration_seconds=match.game_duration_seconds,
                win=participant.win,
                team_id=participant.team_id,
                team_position=participant.team_position,
                champion_id=participant.champion_id,
                champion_name=participant.champion_name,
                champion_level=participant.champion_level,
                kills=participant.kills,
                deaths=participant.deaths,
                assists=participant.assists,
                kda=(participant.kills + participant.assists) / max(participant.deaths, 1),
                total_damage_dealt_to_champions=participant.total_damage_dealt_to_champions,
                total_damage_taken=participant.total_damage_taken,
                gold_earned=participant.gold_earned,
                vision_score=participant.vision_score,
                cs_total=participant.total_minions_killed + participant.neutral_minions_killed,
            )
        )
    return MatchListOut(
        puuid=puuid,
        queue_id=queue_id,
        limit=limit,
        offset=offset,
        count=len(items),
        items=items,
    )


@router.get(
    "/champion-stats",
    response_model=list[ChampionAggregateOut],
    summary="Per-champion aggregates (games, win rate, KDA) for a player.",
)
async def champion_stats(
    puuid: str,
    session: SessionDep,
    queue_id: Annotated[int | None, Query(description="Defaults to SoloQ (420). Pass `0` for all queues.")] = 420,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[ChampionAggregateOut]:
    # `queue_id=0` is a UX shortcut for "no filter"; Riot has no queue 0.
    effective_queue: int | None
    effective_queue = None if queue_id == 0 else queue_id

    aggregates = await champion_aggregates_for_puuid(
        session, puuid, queue_id=effective_queue, limit=limit,
    )

    if not aggregates:
        # An empty list is a fine response too, but make 404 explicit when
        # the player itself is unknown so the caller can distinguish.
        if await get_player_by_puuid(session, puuid) is None:
            raise HTTPException(status_code=404, detail="Player not found")

    return [
        ChampionAggregateOut(
            champion_id=agg.champion_id,
            champion_name=agg.champion_name,
            games=agg.games,
            wins=agg.wins,
            losses=agg.losses,
            win_rate=agg.win_rate,
            kills_avg=agg.kills / agg.games if agg.games else 0.0,
            deaths_avg=agg.deaths / agg.games if agg.games else 0.0,
            assists_avg=agg.assists / agg.games if agg.games else 0.0,
            kda=agg.kda,
        )
        for agg in aggregates
    ]
