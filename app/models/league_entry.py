"""League / ranked entry per player and queue type."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

if TYPE_CHECKING:
    from app.models.player import Player


class LeagueEntry(Base):
    """One row per (player, queue_type) coming from league-v4 entries-by-puuid."""

    __tablename__ = "league_entries"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)

    puuid: Mapped[str] = mapped_column(
        String(96),
        ForeignKey("players.puuid", ondelete="CASCADE"),
        nullable=False,
    )
    queue_type: Mapped[str] = mapped_column(String(32), nullable=False)
    tier: Mapped[str] = mapped_column(String(16), nullable=False)
    division: Mapped[str] = mapped_column(String(4), nullable=False)
    league_points: Mapped[int] = mapped_column(nullable=False, default=0)
    wins: Mapped[int] = mapped_column(nullable=False, default=0)
    losses: Mapped[int] = mapped_column(nullable=False, default=0)
    veteran: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    inactive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    fresh_blood: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    hot_streak: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    league_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    raw: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    player: Mapped["Player"] = relationship(back_populates="league_entries")

    __table_args__ = (
        UniqueConstraint("puuid", "queue_type", name="uq_league_entries_puuid_queue"),
        Index("ix_league_entries_puuid", "puuid"),
    )
