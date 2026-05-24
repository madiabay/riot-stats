"""Aggregations over `match_participants`."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Match, MatchParticipant


@dataclass(slots=True)
class ChampionAggregate:
    champion_id: int
    champion_name: str
    games: int
    wins: int
    losses: int
    kills: int
    deaths: int
    assists: int

    @property
    def win_rate(self) -> float:
        return self.wins / self.games if self.games else 0.0

    @property
    def kda(self) -> float:
        # KDA = (K + A) / max(D, 1)
        return (self.kills + self.assists) / max(self.deaths, 1)


async def champion_aggregates_for_puuid(
    session: AsyncSession,
    puuid: str,
    *,
    queue_id: int | None,
    limit: int,
) -> list[ChampionAggregate]:
    """Per-champion stats for one player, ordered by games desc.

    `queue_id=None` means "all queues". For SoloQ pass `queue_id=420`.
    """

    win_count = func.sum(case((MatchParticipant.win.is_(True), 1), else_=0))
    loss_count = func.sum(case((MatchParticipant.win.is_(False), 1), else_=0))

    stmt = (
        select(
            MatchParticipant.champion_id,
            MatchParticipant.champion_name,
            func.count().label("games"),
            win_count.label("wins"),
            loss_count.label("losses"),
            func.sum(MatchParticipant.kills).label("kills"),
            func.sum(MatchParticipant.deaths).label("deaths"),
            func.sum(MatchParticipant.assists).label("assists"),
        )
        .join(Match, Match.match_id == MatchParticipant.match_id)
        .where(MatchParticipant.puuid == puuid)
        .group_by(MatchParticipant.champion_id, MatchParticipant.champion_name)
        .order_by(func.count().desc(), MatchParticipant.champion_name.asc())
        .limit(limit)
    )
    if queue_id is not None:
        stmt = stmt.where(Match.queue_id == queue_id)

    result = await session.execute(stmt)
    return [
        ChampionAggregate(
            champion_id=row.champion_id,
            champion_name=row.champion_name,
            games=int(row.games or 0),
            wins=int(row.wins or 0),
            losses=int(row.losses or 0),
            kills=int(row.kills or 0),
            deaths=int(row.deaths or 0),
            assists=int(row.assists or 0),
        )
        for row in result.all()
    ]
