"""initial schema: players, league_entries, matches, match_participants

Revision ID: 0001
Revises:
Create Date: 2026-05-24

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "players",
        sa.Column("puuid", sa.String(length=96), primary_key=True),
        sa.Column("game_name", sa.String(length=64), nullable=False),
        sa.Column("tag_line", sa.Text(), nullable=False),
        sa.Column("platform", sa.String(length=8), nullable=False),
        sa.Column("region", sa.String(length=16), nullable=False),
        sa.Column("profile_icon_id", sa.Integer(), nullable=True),
        sa.Column("summoner_level", sa.BigInteger(), nullable=True),
        sa.Column("revision_date", postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("raw_account", postgresql.JSONB(), nullable=True),
        sa.Column("raw_summoner", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_refreshed_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_players_riot_id_lower",
        "players",
        [sa.text("lower(game_name)"), sa.text("lower(tag_line)")],
    )
    op.create_index("ix_players_platform", "players", ["platform"])

    op.create_table(
        "league_entries",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "puuid",
            sa.String(length=96),
            sa.ForeignKey("players.puuid", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("queue_type", sa.String(length=32), nullable=False),
        sa.Column("tier", sa.String(length=16), nullable=False),
        sa.Column("division", sa.String(length=4), nullable=False),
        sa.Column("league_points", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("wins", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("losses", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("veteran", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("inactive", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("fresh_blood", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("hot_streak", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("league_id", sa.String(length=64), nullable=True),
        sa.Column("raw", postgresql.JSONB(), nullable=True),
        sa.Column(
            "updated_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("puuid", "queue_type", name="uq_league_entries_puuid_queue"),
    )
    op.create_index("ix_league_entries_puuid", "league_entries", ["puuid"])

    op.create_table(
        "matches",
        sa.Column("match_id", sa.String(length=32), primary_key=True),
        sa.Column("platform", sa.String(length=8), nullable=False),
        sa.Column("region", sa.String(length=16), nullable=False),
        sa.Column("queue_id", sa.Integer(), nullable=False),
        sa.Column("map_id", sa.Integer(), nullable=True),
        sa.Column("game_mode", sa.String(length=32), nullable=True),
        sa.Column("game_type", sa.String(length=32), nullable=True),
        sa.Column("game_version", sa.String(length=32), nullable=True),
        sa.Column("patch", sa.String(length=16), nullable=True),
        sa.Column("game_creation", postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("game_start", postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("game_end", postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("game_duration_seconds", sa.BigInteger(), nullable=False),
        sa.Column("raw", postgresql.JSONB(), nullable=False),
        sa.Column(
            "ingested_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_matches_queue_creation", "matches", ["queue_id", "game_creation"])

    op.create_table(
        "match_participants",
        sa.Column(
            "match_id",
            sa.String(length=32),
            sa.ForeignKey("matches.match_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("puuid", sa.String(length=96), primary_key=True),
        sa.Column("riot_game_name", sa.String(length=64), nullable=True),
        sa.Column("riot_tag_line", sa.Text(), nullable=True),
        sa.Column("team_id", sa.Integer(), nullable=False),
        sa.Column("team_position", sa.String(length=16), nullable=True),
        sa.Column("individual_position", sa.String(length=16), nullable=True),
        sa.Column("win", sa.Boolean(), nullable=False),
        sa.Column("champion_id", sa.Integer(), nullable=False),
        sa.Column("champion_name", sa.String(length=32), nullable=False),
        sa.Column("champion_level", sa.Integer(), nullable=True),
        sa.Column("kills", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("deaths", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("assists", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "total_damage_dealt_to_champions",
            sa.BigInteger(),
            nullable=False,
            server_default="0",
        ),
        sa.Column("total_damage_taken", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("gold_earned", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("vision_score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_minions_killed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("neutral_minions_killed", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index(
        "ix_participants_puuid_match", "match_participants", ["puuid", "match_id"],
    )
    op.create_index("ix_participants_champion", "match_participants", ["champion_id"])


def downgrade() -> None:
    op.drop_index("ix_participants_champion", table_name="match_participants")
    op.drop_index("ix_participants_puuid_match", table_name="match_participants")
    op.drop_table("match_participants")
    op.drop_index("ix_matches_queue_creation", table_name="matches")
    op.drop_table("matches")
    op.drop_index("ix_league_entries_puuid", table_name="league_entries")
    op.drop_table("league_entries")
    op.drop_index("ix_players_platform", table_name="players")
    op.drop_index("ix_players_riot_id_lower", table_name="players")
    op.drop_table("players")
