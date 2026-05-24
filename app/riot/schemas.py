"""Tolerant Pydantic models for the Riot payloads we care about.

All models use `extra="ignore"`: Riot adds fields constantly and we don't
want a single new key to 500 the ingestion pipeline.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class RiotModel(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class AccountDTO(RiotModel):
    puuid: str
    game_name: str = Field(alias="gameName")
    tag_line: str = Field(alias="tagLine")


class SummonerDTO(RiotModel):
    puuid: str
    profile_icon_id: int | None = Field(default=None, alias="profileIconId")
    summoner_level: int | None = Field(default=None, alias="summonerLevel")
    revision_date: int | None = Field(default=None, alias="revisionDate")


class LeagueEntryDTO(RiotModel):
    queue_type: str = Field(alias="queueType")
    tier: str
    rank: str = "I"
    league_points: int = Field(default=0, alias="leaguePoints")
    wins: int = 0
    losses: int = 0
    veteran: bool = False
    inactive: bool = False
    fresh_blood: bool = Field(default=False, alias="freshBlood")
    hot_streak: bool = Field(default=False, alias="hotStreak")
    league_id: str | None = Field(default=None, alias="leagueId")


class ParticipantDTO(RiotModel):
    puuid: str
    riot_id_game_name: str | None = Field(default=None, alias="riotIdGameName")
    riot_id_tagline: str | None = Field(default=None, alias="riotIdTagline")
    team_id: int = Field(alias="teamId")
    team_position: str | None = Field(default=None, alias="teamPosition")
    individual_position: str | None = Field(default=None, alias="individualPosition")
    win: bool = False

    champion_id: int = Field(alias="championId")
    champion_name: str = Field(alias="championName")
    champ_level: int | None = Field(default=None, alias="champLevel")

    kills: int = 0
    deaths: int = 0
    assists: int = 0

    total_damage_dealt_to_champions: int = Field(
        default=0, alias="totalDamageDealtToChampions",
    )
    total_damage_taken: int = Field(default=0, alias="totalDamageTaken")
    gold_earned: int = Field(default=0, alias="goldEarned")
    vision_score: int = Field(default=0, alias="visionScore")
    total_minions_killed: int = Field(default=0, alias="totalMinionsKilled")
    neutral_minions_killed: int = Field(default=0, alias="neutralMinionsKilled")


class MatchInfoDTO(RiotModel):
    queue_id: int = Field(alias="queueId")
    map_id: int | None = Field(default=None, alias="mapId")
    game_mode: str | None = Field(default=None, alias="gameMode")
    game_type: str | None = Field(default=None, alias="gameType")
    game_version: str | None = Field(default=None, alias="gameVersion")
    # gameCreation is ms since epoch.
    game_creation: int = Field(alias="gameCreation")
    # gameStartTimestamp / gameEndTimestamp are ms since epoch.
    game_start_timestamp: int | None = Field(default=None, alias="gameStartTimestamp")
    game_end_timestamp: int | None = Field(default=None, alias="gameEndTimestamp")
    # In match-v5 the participant-list-bound gameDuration is seconds.
    game_duration: int = Field(alias="gameDuration")
    participants: list[ParticipantDTO]


class MatchDTO(RiotModel):
    info: MatchInfoDTO
