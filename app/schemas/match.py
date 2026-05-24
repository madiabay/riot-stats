"""Match-shaped API responses."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class MatchOut(BaseModel):
    """One match from the perspective of the requested player."""

    model_config = ConfigDict(from_attributes=True)

    match_id: str
    queue_id: int
    game_mode: str | None = None
    patch: str | None = None
    platform: str
    region: str
    game_creation: datetime
    game_duration_seconds: int

    # Per-player slice.
    win: bool
    team_id: int
    team_position: str | None = None
    champion_id: int
    champion_name: str
    champion_level: int | None = None
    kills: int
    deaths: int
    assists: int
    kda: float = Field(description="(K + A) / max(D, 1)")
    total_damage_dealt_to_champions: int
    total_damage_taken: int
    gold_earned: int
    vision_score: int
    cs_total: int = Field(description="totalMinionsKilled + neutralMinionsKilled")


class MatchListOut(BaseModel):
    puuid: str
    queue_id: int | None = Field(default=None, description="filter applied; null = all queues")
    limit: int
    offset: int
    count: int
    items: list[MatchOut]


class ChampionAggregateOut(BaseModel):
    champion_id: int
    champion_name: str
    games: int
    wins: int
    losses: int
    win_rate: float = Field(description="0..1")
    kills_avg: float
    deaths_avg: float
    assists_avg: float
    kda: float = Field(description="(K + A) / max(D, 1) over all games")
