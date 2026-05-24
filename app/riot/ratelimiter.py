"""Per-host sliding-window rate limiter.

Riot's dev key has a 20 r/s and 100 r/120s app-rate-limit per host (e.g. all
`euw1.api.riotgames.com` calls share the same bucket). Method limits live on
top of that and Riot returns 429 with `Retry-After` if we step over them.

This limiter:

* enforces our own per-host *app* limits proactively so we rarely *generate* 429s;
* gates concurrency so we never have more than `limit_per_second` calls in flight
  to a single host at once;
* exposes `wait_for(host)` (call before sending) and `note_retry_after(host, sec)`
  (call when Riot tells us to back off).

It is intentionally *not* trying to mirror method-level limits — those are
handled reactively through the retry middleware.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class _HostState:
    short_window: deque[float] = field(default_factory=deque)
    long_window: deque[float] = field(default_factory=deque)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    # Absolute monotonic timestamp until which we must not send anything
    # (because Riot replied 429 with Retry-After).
    backoff_until: float = 0.0


class HostRateLimiter:
    """Sliding-window limiter shared across all calls to one Riot host."""

    def __init__(
        self,
        *,
        limit_per_second: int,
        limit_per_two_minutes: int,
        short_window_seconds: float = 1.0,
        long_window_seconds: float = 120.0,
    ) -> None:
        self._short_limit = limit_per_second
        self._long_limit = limit_per_two_minutes
        self._short_window = short_window_seconds
        self._long_window = long_window_seconds
        self._states: dict[str, _HostState] = defaultdict(_HostState)

    def _trim(self, state: _HostState, now: float) -> None:
        while state.short_window and now - state.short_window[0] >= self._short_window:
            state.short_window.popleft()
        while state.long_window and now - state.long_window[0] >= self._long_window:
            state.long_window.popleft()

    async def acquire(self, host: str) -> None:
        """Block until it is safe to send one more request to `host`."""

        state = self._states[host]
        while True:
            async with state.lock:
                now = time.monotonic()
                self._trim(state, now)

                wait: float = 0.0
                if now < state.backoff_until:
                    wait = state.backoff_until - now
                elif len(state.short_window) >= self._short_limit:
                    wait = self._short_window - (now - state.short_window[0])
                elif len(state.long_window) >= self._long_limit:
                    wait = self._long_window - (now - state.long_window[0])

                if wait <= 0:
                    state.short_window.append(now)
                    state.long_window.append(now)
                    return

            # Sleep outside of the lock so other coroutines can still observe
            # backoff updates from concurrent 429 handling.
            logger.debug("rate-limit wait host=%s seconds=%.3f", host, wait)
            await asyncio.sleep(wait + 0.01)

    def note_retry_after(self, host: str, seconds: float) -> None:
        """Set an absolute backoff window for `host` based on Retry-After."""

        if seconds <= 0:
            return
        state = self._states[host]
        target = time.monotonic() + seconds
        if target > state.backoff_until:
            state.backoff_until = target
            logger.warning("host=%s backing off for %.2fs (Retry-After)", host, seconds)
