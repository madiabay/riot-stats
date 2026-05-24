"""Match aggregate (match-v5)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import BigInteger, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

if TYPE_CHECKING:
    from app.models.participant import MatchParticipant


class Match(Base):
    """One row per Riot match id (e.g. EUW1_7829724695)."""

    __tablename__ = "matches"

    match_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    # Platform prefix parsed out of the match id (EUW1, NA1, ...).
    platform: Mapped[str] = mapped_column(String(8), nullable=False)
    # Regional cluster the match was fetched from (europe, americas, asia, sea).
    region: Mapped[str] = mapped_column(String(16), nullable=False)

    queue_id: Mapped[int] = mapped_column(nullable=False)
    map_id: Mapped[int | None] = mapped_column(nullable=True)
    game_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    game_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    game_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # First two segments of game_version, e.g. "16.8".
    patch: Mapped[str | None] = mapped_column(String(16), nullable=True)

    game_creation: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False,
    )
    game_start: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True,
    )
    game_end: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True,
    )
    game_duration_seconds: Mapped[int] = mapped_column(BigInteger, nullable=False)

    raw: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)

    ingested_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), server_default=func.now(), nullable=False,
    )

    participants: Mapped[list["MatchParticipant"]] = relationship(
        back_populates="match",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    __table_args__ = (
        Index("ix_matches_queue_creation", "queue_id", "game_creation"),
    )
