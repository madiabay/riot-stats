"""Player and league-entry persistence."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import LeagueEntry, Player


async def get_player_by_puuid(session: AsyncSession, puuid: str) -> Player | None:
    return await session.get(Player, puuid)


async def get_player_by_riot_id(
    session: AsyncSession, game_name: str, tag_line: str,
) -> Player | None:
    stmt = select(Player).where(
        func.lower(Player.game_name) == game_name.lower(),
        func.lower(Player.tag_line) == tag_line.lower(),
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def upsert_player(
    session: AsyncSession,
    *,
    puuid: str,
    game_name: str,
    tag_line: str,
    platform: str,
    region: str,
    profile_icon_id: int | None,
    summoner_level: int | None,
    revision_date: datetime | None,
    raw_account: dict[str, Any] | None,
    raw_summoner: dict[str, Any] | None,
    mark_refreshed: bool = False,
) -> Player:
    """Insert-or-update a player by PUUID. Mutable fields are refreshed."""

    now = datetime.now(timezone.utc)
    values: dict[str, Any] = {
        "puuid": puuid,
        "game_name": game_name,
        "tag_line": tag_line,
        "platform": platform,
        "region": region,
        "profile_icon_id": profile_icon_id,
        "summoner_level": summoner_level,
        "revision_date": revision_date,
        "raw_account": raw_account,
        "raw_summoner": raw_summoner,
        "updated_at": now,
    }
    if mark_refreshed:
        values["last_refreshed_at"] = now

    stmt = pg_insert(Player).values(**values)
    update_cols = {
        k: stmt.excluded[k]
        for k in values
        if k not in {"puuid"}
    }
    stmt = stmt.on_conflict_do_update(index_elements=[Player.puuid], set_=update_cols)
    await session.execute(stmt)

    player = await session.get(Player, puuid)
    assert player is not None
    return player


async def touch_refreshed_at(session: AsyncSession, puuid: str) -> None:
    """Bump last_refreshed_at without touching profile fields."""

    now = datetime.now(timezone.utc)
    await session.execute(
        update(Player)
        .where(Player.puuid == puuid)
        .values(last_refreshed_at=now, updated_at=now)
    )


async def replace_league_entries(
    session: AsyncSession, puuid: str, entries: list[dict[str, Any]],
) -> None:
    """Replace all league_entries for a player atomically.

    Riot returns the full set on every call, so the cleanest correct strategy
    is delete-and-insert. Done in one transaction.
    """

    await session.execute(delete(LeagueEntry).where(LeagueEntry.puuid == puuid))
    for e in entries:
        session.add(LeagueEntry(puuid=puuid, **e))
