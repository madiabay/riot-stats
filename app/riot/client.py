"""Asynchronous Riot API client.

Single `httpx.AsyncClient` per process. Routes to the correct platform/regional
host, applies a per-host token-bucket rate limiter, retries on 429/5xx with
respect to `Retry-After`, fails fast on 401/403.
"""

from __future__ import annotations

import asyncio
import logging
import random
from typing import Any
from urllib.parse import quote

import httpx

from app.config import Settings, get_settings
from app.riot.exceptions import (
    RiotAPIError,
    RiotAuthError,
    RiotNotFoundError,
    RiotRateLimitError,
    RiotServerError,
)
from app.riot.ratelimiter import HostRateLimiter
from app.riot.routing import platform_host, region_host

logger = logging.getLogger(__name__)

_MAX_RETRIES = 5
_BACKOFF_BASE = 0.5
_BACKOFF_CAP = 30.0


class RiotAPIClient:
    """High-level Riot API client. Designed to be a process singleton."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._client: httpx.AsyncClient | None = None
        self._limiter = HostRateLimiter(
            limit_per_second=self._settings.riot_limit_per_second,
            limit_per_two_minutes=self._settings.riot_limit_per_two_minutes,
        )

    async def __aenter__(self) -> "RiotAPIClient":
        await self.start()
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def start(self) -> None:
        if self._client is not None:
            return
        timeout = httpx.Timeout(self._settings.riot_http_timeout, connect=5.0)
        limits = httpx.Limits(max_connections=50, max_keepalive_connections=20)
        self._client = httpx.AsyncClient(
            timeout=timeout,
            limits=limits,
            headers={
                "X-Riot-Token": self._settings.riot_api_key.get_secret_value(),
                "Accept": "application/json",
                "User-Agent": "riot-stats/0.1 (+https://github.com/local/riot-stats)",
            },
            http2=False,
        )
        logger.info("Riot HTTP client started")

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _get(self, host: str, path: str) -> Any:
        """GET `https://{host}{path}` with rate-limit gating and retries."""

        if self._client is None:
            raise RuntimeError("RiotAPIClient is not started")

        url = f"https://{host}{path}"
        last_error: Exception | None = None

        for attempt in range(1, _MAX_RETRIES + 1):
            await self._limiter.acquire(host)
            try:
                response = await self._client.get(url)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                backoff = _compute_backoff(attempt)
                logger.warning(
                    "transport error host=%s path=%s attempt=%d err=%s backoff=%.2fs",
                    host, path, attempt, exc.__class__.__name__, backoff,
                )
                await asyncio.sleep(backoff)
                continue

            status = response.status_code
            if 200 <= status < 300:
                if status == 204 or not response.content:
                    return None
                return response.json()

            if status == 401 or status == 403:
                raise RiotAuthError(
                    f"Riot rejected the API key with HTTP {status} for {path}",
                    status_code=status,
                )

            if status == 404:
                raise RiotNotFoundError(
                    f"Riot returned 404 for {path}", status_code=404,
                )

            if status == 429:
                retry_after = _parse_retry_after(response)
                self._limiter.note_retry_after(host, retry_after)
                last_error = RiotRateLimitError(
                    f"429 from {host}{path}", retry_after=retry_after,
                )
                logger.warning(
                    "429 host=%s path=%s attempt=%d retry_after=%.2fs",
                    host, path, attempt, retry_after,
                )
                await asyncio.sleep(retry_after + random.uniform(0, 0.25))
                continue

            if 500 <= status < 600:
                last_error = RiotServerError(
                    f"{status} from {host}{path}", status_code=status,
                )
                backoff = _compute_backoff(attempt)
                logger.warning(
                    "5xx host=%s path=%s attempt=%d status=%d backoff=%.2fs",
                    host, path, attempt, status, backoff,
                )
                await asyncio.sleep(backoff)
                continue

            raise RiotAPIError(
                f"Unexpected {status} from {host}{path}: {response.text[:200]}",
                status_code=status,
            )

        # Retries exhausted.
        if isinstance(last_error, RiotAPIError):
            raise last_error
        raise RiotServerError(
            f"Retries exhausted for {host}{path}: {last_error!r}",
        )

    async def get_account_by_riot_id(
        self, game_name: str, tag_line: str, *, region: str,
    ) -> dict[str, Any]:
        """account-v1: resolve a Riot ID into a PUUID. Regional host."""

        path = f"/riot/account/v1/accounts/by-riot-id/{quote(game_name)}/{quote(tag_line)}"
        data = await self._get(region_host(region), path)
        return data  # type: ignore[no-any-return]

    async def get_account_by_puuid(self, puuid: str, *, region: str) -> dict[str, Any]:
        path = f"/riot/account/v1/accounts/by-puuid/{quote(puuid)}"
        data = await self._get(region_host(region), path)
        return data  # type: ignore[no-any-return]

    async def get_summoner_by_puuid(
        self, puuid: str, *, platform: str,
    ) -> dict[str, Any]:
        """summoner-v4. Platform host."""

        path = f"/lol/summoner/v4/summoners/by-puuid/{quote(puuid)}"
        data = await self._get(platform_host(platform), path)
        return data  # type: ignore[no-any-return]

    async def get_league_entries_by_puuid(
        self, puuid: str, *, platform: str,
    ) -> list[dict[str, Any]]:
        """league-v4 entries by PUUID. Returns SoloQ + Flex (+ TFT depending on key)."""

        path = f"/lol/league/v4/entries/by-puuid/{quote(puuid)}"
        data = await self._get(platform_host(platform), path)
        return data or []  # type: ignore[return-value]

    async def get_match_ids_by_puuid(
        self,
        puuid: str,
        *,
        region: str,
        start: int = 0,
        count: int = 20,
        queue: int | None = None,
        start_time: int | None = None,
        end_time: int | None = None,
    ) -> list[str]:
        """match-v5 ids. Regional host. `count` <= 100, `start_time` in seconds."""

        params: list[str] = [f"start={start}", f"count={count}"]
        if queue is not None:
            params.append(f"queue={queue}")
        if start_time is not None:
            params.append(f"startTime={start_time}")
        if end_time is not None:
            params.append(f"endTime={end_time}")
        qs = "&".join(params)
        path = f"/lol/match/v5/matches/by-puuid/{quote(puuid)}/ids?{qs}"
        data = await self._get(region_host(region), path)
        return data or []  # type: ignore[return-value]

    async def get_match(self, match_id: str, *, region: str) -> dict[str, Any]:
        """match-v5 details by id. Regional host."""

        path = f"/lol/match/v5/matches/{quote(match_id)}"
        data = await self._get(region_host(region), path)
        return data  # type: ignore[no-any-return]


def _parse_retry_after(response: httpx.Response) -> float:
    raw = response.headers.get("Retry-After")
    if not raw:
        return 1.0
    try:
        return max(0.0, float(raw))
    except ValueError:
        return 1.0


def _compute_backoff(attempt: int) -> float:
    base = min(_BACKOFF_CAP, _BACKOFF_BASE * (2 ** (attempt - 1)))
    # Full-jitter exponential backoff (AWS-style).
    return random.uniform(0.0, base)
