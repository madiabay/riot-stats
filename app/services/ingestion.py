"""Ingestion pipeline: resolve players and pull their matches into Postgres.

Operations:

* `resolve_and_upsert_player(game_name, tag_line, platform)` - turn a Riot ID
  into a stored `Player` row (PUUID stable). Idempotent.
* `refresh_player(puuid)` - re-pull profile, ranked entries, and the most
  recent N match ids. Only matches we don't have are fetched in full and
  inserted.

Design notes:

* All Riot calls go through the shared rate-limited `RiotAPIClient`.
* Match writes use ON CONFLICT DO NOTHING so the same call twice never
  produces duplicates or fights another worker.
* We commit per match (small transactions) so a 429 mid-batch never loses
  the matches we already wrote.
* PUUID is the only identity we store. Riot IDs are refreshed every time but
  never treated as primary key.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from app.config import Settings, get_settings
from app.core.exceptions import PlayerNotFoundError
from app.db import get_session_factory
from app.repositories import matches as match_repo
from app.repositories import players as player_repo
from app.riot.client import RiotAPIClient
from app.riot.exceptions import RiotNotFoundError
from app.riot.routing import (
    platform_to_account_region,
    platform_to_region,
    region_from_match_id,
)
from app.riot.schemas import (
    AccountDTO,
    LeagueEntryDTO,
    MatchDTO,
    ParticipantDTO,
    SummonerDTO,
)

logger = logging.getLogger(__name__)


class IngestionService:
    """Use one instance per process. Stateless apart from injected deps."""

    def __init__(
        self,
        riot: RiotAPIClient,
        *,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._riot = riot
        self._sessions = session_factory or get_session_factory()
        self._settings = settings or get_settings()

    # ----------------------------------------------------------- player resolve

    async def resolve_and_upsert_player(
        self, game_name: str, tag_line: str, *, platform: str | None = None,
    ) -> str:
        """Resolve a Riot ID to a stored player and return its PUUID."""

        platform = (platform or self._settings.default_platform).lower()
        region = platform_to_region(platform)
        # account-v1 only serves americas/asia/europe — SEA platforms route to asia.
        account_region = platform_to_account_region(platform)

        try:
            account_raw = await self._riot.get_account_by_riot_id(
                game_name, tag_line, region=account_region,
            )
        except RiotNotFoundError as e:
            raise PlayerNotFoundError(
                f"No Riot account for {game_name}#{tag_line} (account region {account_region})",
            ) from e

        account = AccountDTO.model_validate(account_raw)

        # summoner-v4 is optional information; tolerate 404 (deleted summoner).
        summoner_raw: dict[str, Any] | None = None
        try:
            summoner_raw = await self._riot.get_summoner_by_puuid(
                account.puuid, platform=platform,
            )
        except RiotNotFoundError:
            logger.info("No summoner profile on %s for puuid=%s", platform, account.puuid)

        summoner: SummonerDTO | None = (
            SummonerDTO.model_validate(summoner_raw) if summoner_raw else None
        )
        revision_date = (
            datetime.fromtimestamp(summoner.revision_date / 1000, tz=timezone.utc)
            if summoner and summoner.revision_date
            else None
        )

        async with self._sessions() as session, session.begin():
            await player_repo.upsert_player(
                session,
                puuid=account.puuid,
                game_name=account.game_name,
                tag_line=account.tag_line,
                platform=platform,
                region=region,
                profile_icon_id=summoner.profile_icon_id if summoner else None,
                summoner_level=summoner.summoner_level if summoner else None,
                revision_date=revision_date,
                raw_account=account_raw,
                raw_summoner=summoner_raw,
            )

        return account.puuid

    # ---------------------------------------------------------------- refresh

    async def refresh_player(self, puuid: str) -> dict[str, int]:
        """Re-pull profile / ranked / latest matches for one player.

        Returns a small report with counters: matches_found, matches_new,
        matches_skipped (404 from Riot), ranked_entries.
        """

        report = {"matches_found": 0, "matches_new": 0, "matches_skipped": 0, "ranked": 0}

        async with self._sessions() as session:
            player = await player_repo.get_player_by_puuid(session, puuid)
        if player is None:
            raise PlayerNotFoundError(f"Unknown puuid {puuid}")

        platform = player.platform
        region = player.region
        account_region = platform_to_account_region(platform)

        # Refresh account + summoner (Riot ID can change).
        try:
            account_raw = await self._riot.get_account_by_puuid(puuid, region=account_region)
            account = AccountDTO.model_validate(account_raw)
        except RiotNotFoundError as e:
            raise PlayerNotFoundError(
                f"Riot says puuid {puuid} no longer exists",
            ) from e

        summoner_raw: dict[str, Any] | None = None
        try:
            summoner_raw = await self._riot.get_summoner_by_puuid(puuid, platform=platform)
        except RiotNotFoundError:
            logger.info("Summoner gone on %s for puuid=%s", platform, puuid)

        summoner: SummonerDTO | None = (
            SummonerDTO.model_validate(summoner_raw) if summoner_raw else None
        )
        revision_date = (
            datetime.fromtimestamp(summoner.revision_date / 1000, tz=timezone.utc)
            if summoner and summoner.revision_date
            else None
        )

        async with self._sessions() as session, session.begin():
            await player_repo.upsert_player(
                session,
                puuid=puuid,
                game_name=account.game_name,
                tag_line=account.tag_line,
                platform=platform,
                region=region,
                profile_icon_id=summoner.profile_icon_id if summoner else None,
                summoner_level=summoner.summoner_level if summoner else None,
                revision_date=revision_date,
                raw_account=account_raw,
                raw_summoner=summoner_raw,
                mark_refreshed=True,
            )

        # Ranked.
        try:
            entries_raw = await self._riot.get_league_entries_by_puuid(
                puuid, platform=platform,
            )
        except RiotNotFoundError:
            entries_raw = []

        normalised: list[dict[str, Any]] = []
        for raw in entries_raw:
            entry = LeagueEntryDTO.model_validate(raw)
            normalised.append(
                {
                    "queue_type": entry.queue_type,
                    "tier": entry.tier,
                    "division": entry.rank,
                    "league_points": entry.league_points,
                    "wins": entry.wins,
                    "losses": entry.losses,
                    "veteran": entry.veteran,
                    "inactive": entry.inactive,
                    "fresh_blood": entry.fresh_blood,
                    "hot_streak": entry.hot_streak,
                    "league_id": entry.league_id,
                    "raw": raw,
                }
            )
        report["ranked"] = len(normalised)
        async with self._sessions() as session, session.begin():
            await player_repo.replace_league_entries(session, puuid, normalised)

        # Matches.
        try:
            match_ids = await self._riot.get_match_ids_by_puuid(
                puuid, region=region, start=0, count=self._settings.match_history_depth,
            )
        except RiotNotFoundError:
            match_ids = []
        report["matches_found"] = len(match_ids)

        if not match_ids:
            return report

        async with self._sessions() as session:
            known = await match_repo.existing_match_ids(session, match_ids)
        missing = [m for m in match_ids if m not in known]

        if not missing:
            return report

        logger.info(
            "puuid=%s history=%d known=%d to_fetch=%d",
            puuid, len(match_ids), len(known), len(missing),
        )

        for match_id in missing:
            try:
                raw = await self._riot.get_match(
                    match_id, region=region_from_match_id(match_id),
                )
            except RiotNotFoundError:
                logger.info("match %s missing upstream, skipping", match_id)
                report["matches_skipped"] += 1
                continue

            match_row, participant_rows = _normalise_match(raw, match_id=match_id)
            try:
                async with self._sessions() as session, session.begin():
                    await match_repo.insert_match(
                        session, match=match_row, participants=participant_rows,
                    )
                report["matches_new"] += 1
            except Exception:
                logger.exception("Failed to persist match %s", match_id)
                raise

        return report


# --------------------------------------------------------------------- helpers


def _patch_from_version(game_version: str | None) -> str | None:
    if not game_version:
        return None
    parts = game_version.split(".")
    if len(parts) >= 2:
        return f"{parts[0]}.{parts[1]}"
    return game_version


def _normalise_match(
    raw: dict[str, Any], *, match_id: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Turn one raw match-v5 payload into rows for `matches` and `match_participants`.

    We keep the full raw payload in `matches.raw` so any future analytical need
    can be served without re-fetching from Riot.
    """

    match_dto = MatchDTO.model_validate(raw)
    info = match_dto.info

    platform_prefix = match_id.split("_", 1)[0]
    platform = platform_prefix.lower()
    region = platform_to_region(platform)

    # gameDuration unit changed in patch 11.20 (Oct 2021):
    #   * pre-11.20: milliseconds, NO gameEndTimestamp in response
    #   * post-11.20: seconds, has gameEndTimestamp
    # The discriminator is the presence of gameEndTimestamp.
    if info.game_end_timestamp is None:
        duration_seconds = int(info.game_duration // 1000)
    else:
        duration_seconds = int(info.game_duration)

    match_row: dict[str, Any] = {
        "match_id": match_id,
        "platform": platform,
        "region": region,
        "queue_id": info.queue_id,
        "map_id": info.map_id,
        "game_mode": info.game_mode,
        "game_type": info.game_type,
        "game_version": info.game_version,
        "patch": _patch_from_version(info.game_version),
        # gameCreation is ms since epoch.
        "game_creation": datetime.fromtimestamp(info.game_creation / 1000, tz=timezone.utc),
        "game_start": (
            datetime.fromtimestamp(info.game_start_timestamp / 1000, tz=timezone.utc)
            if info.game_start_timestamp
            else None
        ),
        "game_end": (
            datetime.fromtimestamp(info.game_end_timestamp / 1000, tz=timezone.utc)
            if info.game_end_timestamp
            else None
        ),
        "game_duration_seconds": duration_seconds,
        "raw": raw,
    }

    participants: list[dict[str, Any]] = []
    for p_dto in info.participants:
        participants.append(_participant_row(p_dto, match_id=match_id))
    return match_row, participants


def _participant_row(p: ParticipantDTO, *, match_id: str) -> dict[str, Any]:
    return {
        "match_id": match_id,
        "puuid": p.puuid,
        "riot_game_name": p.riot_id_game_name,
        "riot_tag_line": p.riot_id_tagline,
        "team_id": p.team_id,
        "team_position": p.team_position or None,
        "individual_position": p.individual_position or None,
        "win": p.win,
        "champion_id": p.champion_id,
        "champion_name": p.champion_name,
        "champion_level": p.champ_level,
        "kills": p.kills,
        "deaths": p.deaths,
        "assists": p.assists,
        "total_damage_dealt_to_champions": p.total_damage_dealt_to_champions,
        "total_damage_taken": p.total_damage_taken,
        "gold_earned": p.gold_earned,
        "vision_score": p.vision_score,
        "total_minions_killed": p.total_minions_killed,
        "neutral_minions_killed": p.neutral_minions_killed,
    }
