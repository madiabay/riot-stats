"""Player-shaped API responses."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class LeagueEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    queue_type: str = Field(description="e.g. RANKED_SOLO_5x5, RANKED_FLEX_SR")
    tier: str
    division: str = Field(description='Roman division, "I" for Master+')
    league_points: int
    wins: int
    losses: int
    hot_streak: bool
    veteran: bool
    fresh_blood: bool
    inactive: bool

    @property
    def games(self) -> int:
        return self.wins + self.losses


class PlayerSummaryOut(BaseModel):
    """Lightweight representation used by listing endpoints."""

    model_config = ConfigDict(from_attributes=True)

    puuid: str
    game_name: str
    tag_line: str
    platform: str
    region: str
    profile_icon_id: int | None = None
    summoner_level: int | None = None
    last_refreshed_at: datetime | None = None


class PlayerOut(PlayerSummaryOut):
    """Full profile + ranked snapshot."""

    league_entries: list[LeagueEntryOut] = Field(default_factory=list)
