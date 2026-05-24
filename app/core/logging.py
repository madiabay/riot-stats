"""Logging configuration that never leaks the Riot API key."""

from __future__ import annotations

import logging
import re
from logging.config import dictConfig

from app.config import get_settings

_RIOT_KEY_RE = re.compile(r"RGAPI-[0-9a-fA-F-]{36}")


class RiotKeyRedactor(logging.Filter):
    """Replace any Riot API key that may sneak into a log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str) and "RGAPI-" in record.msg:
            record.msg = _RIOT_KEY_RE.sub("RGAPI-***REDACTED***", record.msg)
        if record.args:
            try:
                redacted = tuple(
                    _RIOT_KEY_RE.sub("RGAPI-***REDACTED***", arg) if isinstance(arg, str) else arg
                    for arg in record.args  # type: ignore[union-attr]
                )
                record.args = redacted
            except TypeError:
                # record.args is a mapping; leave it alone.
                pass
        return True


def configure_logging() -> None:
    settings = get_settings()
    level = settings.log_level.upper()

    dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "filters": {
                "redact_key": {"()": RiotKeyRedactor},
            },
            "formatters": {
                "default": {
                    "format": "%(asctime)s %(levelname)-8s [%(name)s] %(message)s",
                    "datefmt": "%Y-%m-%dT%H:%M:%S%z",
                },
            },
            "handlers": {
                "default": {
                    "class": "logging.StreamHandler",
                    "formatter": "default",
                    "filters": ["redact_key"],
                },
            },
            "loggers": {
                "": {"handlers": ["default"], "level": level},
                "uvicorn.access": {"handlers": ["default"], "level": "INFO", "propagate": False},
                "uvicorn.error": {"handlers": ["default"], "level": "INFO", "propagate": False},
                "httpx": {"level": "WARNING"},
                "httpcore": {"level": "WARNING"},
                "sqlalchemy.engine": {"level": "WARNING"},
            },
        }
    )
