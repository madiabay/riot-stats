"""Per-player participation in a match (normalised slice of `participants[i]`)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

if TYPE_CHECKING:
    from app.models.match import Match


class MatchParticipant(Base):
    """Normalised slice of a match participant.

    Composite primary key (match_id, puuid). The full Riot participant payload
    (including the ~126 `challenges` fields) lives in `matches.raw` so we never
    have to mutate this table when Riot ships new fields.
    """

    __tablename__ = "match_participants"

    match_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("matches.match_id", ondelete="CASCADE"),
        primary_key=True,
    )
    puuid: Mapped[str] = mapped_column(String(96), primary_key=True)

    # Riot ID at match time - useful when displaying old matches whose players
    # have renamed since. NOT a foreign key (we may not have ingested them).
    riot_game_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    riot_tag_line: Mapped[str | None] = mapped_column(String, nullable=True)

    team_id: Mapped[int] = mapped_column(nullable=False)
    team_position: Mapped[str | None] = mapped_column(String(16), nullable=True)
    individual_position: Mapped[str | None] = mapped_column(String(16), nullable=True)
    win: Mapped[bool] = mapped_column(Boolean, nullable=False)

    champion_id: Mapped[int] = mapped_column(nullable=False)
    champion_name: Mapped[str] = mapped_column(String(32), nullable=False)
    champion_level: Mapped[int | None] = mapped_column(nullable=True)

    kills: Mapped[int] = mapped_column(nullable=False, default=0)
    deaths: Mapped[int] = mapped_column(nullable=False, default=0)
    assists: Mapped[int] = mapped_column(nullable=False, default=0)

    total_damage_dealt_to_champions: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0,
    )
    total_damage_taken: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    gold_earned: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    vision_score: Mapped[int] = mapped_column(nullable=False, default=0)
    total_minions_killed: Mapped[int] = mapped_column(nullable=False, default=0)
    neutral_minions_killed: Mapped[int] = mapped_column(nullable=False, default=0)

    match: Mapped["Match"] = relationship(back_populates="participants")

    __table_args__ = (
        Index("ix_participants_puuid_match", "puuid", "match_id"),
        Index("ix_participants_champion", "champion_id"),
    )
