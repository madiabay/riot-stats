"""Domain-level exceptions."""

from __future__ import annotations


class RiotStatsError(Exception):
    """Base class for all domain errors."""


class PlayerNotFoundError(RiotStatsError):
    """Raised when a player can not be found locally or upstream."""
