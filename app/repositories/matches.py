"""Match persistence and per-player listing."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Match, MatchParticipant


async def existing_match_ids(
    session: AsyncSession, match_ids: list[str],
) -> set[str]:
    """Return the subset of `match_ids` already stored locally."""

    if not match_ids:
        return set()
    stmt = select(Match.match_id).where(Match.match_id.in_(match_ids))
    result = await session.execute(stmt)
    return {row[0] for row in result.all()}


async def insert_match(
    session: AsyncSession,
    *,
    match: dict[str, Any],
    participants: list[dict[str, Any]],
) -> None:
    """Insert one match + its participants. No-op if match already exists."""

    stmt = pg_insert(Match).values(**match).on_conflict_do_nothing(
        index_elements=[Match.match_id],
    )
    await session.execute(stmt)

    if participants:
        p_stmt = (
            pg_insert(MatchParticipant)
            .values(participants)
            .on_conflict_do_nothing(
                index_elements=[MatchParticipant.match_id, MatchParticipant.puuid],
            )
        )
        await session.execute(p_stmt)


async def list_matches_for_puuid(
    session: AsyncSession,
    puuid: str,
    *,
    limit: int = 20,
    offset: int = 0,
    queue_id: int | None = None,
) -> list[tuple[Match, MatchParticipant]]:
    """Return latest matches for a player joined with their participant row."""

    stmt = (
        select(Match, MatchParticipant)
        .join(MatchParticipant, MatchParticipant.match_id == Match.match_id)
        .where(MatchParticipant.puuid == puuid)
        .order_by(Match.game_creation.desc())
        .limit(limit)
        .offset(offset)
    )
    if queue_id is not None:
        stmt = stmt.where(Match.queue_id == queue_id)
    result = await session.execute(stmt)
    return [tuple(row) for row in result.all()]  # type: ignore[misc]
