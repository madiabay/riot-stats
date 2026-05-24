"""Riot client errors."""

from __future__ import annotations


class RiotAPIError(Exception):
    """Base for Riot client errors."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class RiotAuthError(RiotAPIError):
    """401 / 403 - typically an invalid or expired key. Fail fast, do not retry."""


class RiotNotFoundError(RiotAPIError):
    """404 - missing summoner / old match id / deleted account."""


class RiotRateLimitError(RiotAPIError):
    """429 after retries exhausted."""

    def __init__(self, message: str, *, retry_after: float | None = None) -> None:
        super().__init__(message, status_code=429)
        self.retry_after = retry_after


class RiotServerError(RiotAPIError):
    """5xx after retries exhausted."""
