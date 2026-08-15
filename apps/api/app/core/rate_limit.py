"""Rate limiting using a simple sliding window.

Production uses Redis via a CacheBackend; a local in-memory fallback exists for
single-process dev. Bucketing is per (key, window) with atomic increments.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from app.core.errors import RateLimitedError


class RateLimitStore:
    """Interface-compatible store. Redis-backed in prod, memory fallback in dev."""

    async def incr(self, key: str, window: int) -> int:
        raise NotImplementedError

    async def reset(self, key: str) -> None:
        raise NotImplementedError


@dataclass
class _WindowCounter:
    window_start: float
    count: int


class MemoryRateLimitStore(RateLimitStore):
    """Single-process dev store. NOT safe across multiple API processes."""

    def __init__(self) -> None:
        self._buckets: dict[str, list[_WindowCounter]] = {}

    async def incr(self, key: str, window: int) -> int:
        now = time.time()
        buckets = self._buckets.setdefault(key, [])
        current = [_WindowCounter(now, 0)]
        kept: list[_WindowCounter] = []
        for b in buckets:
            if now - b.window_start < window:
                kept.append(b)
        self._buckets[key] = kept + current
        # total in last window
        return sum(b.count for b in self._buckets[key]) + 1

    async def reset(self, key: str) -> None:
        self._buckets.pop(key, None)


_store: RateLimitStore = MemoryRateLimitStore()


def set_rate_limit_store(store: RateLimitStore) -> None:
    global _store
    _store = store


async def check_rate_limit(key: str, limit: int, window_seconds: int = 60) -> None:
    current = await _store.incr(f"rl:{key}", window_seconds)
    if current > limit:
        raise RateLimitedError("Too many requests. Please try again later.")


async def reset_rate_limit(key: str) -> None:
    await _store.reset(f"rl:{key}")
