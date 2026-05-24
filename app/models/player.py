"""Player aggregate root: identified by PUUID, indexed by Riot ID."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import BigInteger, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

if TYPE_CHECKING:
    from app.models.league_entry import LeagueEntry


class Player(Base):
    """Stable representation of a League player.

    Identity is PUUID (cross-region, ~78 chars). Riot ID (`game_name#tag_line`)
    is mutable but indexed for lookups. `tag_line` is stored as `text` because
    it can contain non-ASCII characters.
    """

    __tablename__ = "players"

    puuid: Mapped[str] = mapped_column(String(96), primary_key=True)

    # Riot ID parts (mutable - reindexed on every refresh).
    game_name: Mapped[str] = mapped_column(String(64), nullable=False)
    tag_line: Mapped[str] = mapped_column(String, nullable=False)

    # Where the summoner currently lives (platform host, e.g. euw1).
    platform: Mapped[str] = mapped_column(String(8), nullable=False)
    # Riot regional cluster derived from platform (e.g. europe).
    region: Mapped[str] = mapped_column(String(16), nullable=False)

    profile_icon_id: Mapped[int | None] = mapped_column(nullable=True)
    summoner_level: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    revision_date: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)

    raw_account: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    raw_summoner: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    last_refreshed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True,
    )

    league_entries: Mapped[list["LeagueEntry"]] = relationship(
        back_populates="player",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    __table_args__ = (
        Index(
            "ix_players_riot_id_lower",
            func.lower(game_name),
            func.lower(tag_line),
        ),
        Index("ix_players_platform", "platform"),
    )

    def __repr__(self) -> str:
        return f"Player(puuid={self.puuid[:12]}…, riot_id={self.game_name}#{self.tag_line})"
