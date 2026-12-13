"""High-level Token Bucket and Sliding Window rate limiter interfaces."""

from __future__ import annotations

import time
from collections.abc import Callable

from rate_limiter_bench.backends import InMemoryBackend, RateBackend
from rate_limiter_bench.models import RateLimitDecision


class TokenBucketLimiter:
    """Rate limiter enforcing burst capacity plus steady token refill rate."""

    def __init__(
        self,
        capacity: int,
        refill_per_sec: float,
        backend: RateBackend | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if capacity <= 0 or refill_per_sec <= 0:
            raise ValueError("capacity and refill_per_sec must be positive")
        self.capacity = capacity
        self.refill_per_sec = refill_per_sec
        self.backend = backend or InMemoryBackend()
        self.clock = clock

    def allow(self, key: str, cost: int = 1) -> RateLimitDecision:
        """Consume `cost` tokens for `key` if available."""
        return self.backend.consume_token_bucket(
            key=key,
            capacity=self.capacity,
            refill_rate=self.refill_per_sec,
            now=self.clock(),
            cost=cost,
        )


class SlidingWindowLimiter:
    """Exact sliding-window rate limiter capping requests in any trailing `window_sec`."""

    def __init__(
        self,
        limit: int,
        window_sec: float,
        backend: RateBackend | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if limit <= 0 or window_sec <= 0:
            raise ValueError("limit and window_sec must be positive")
        self.limit = limit
        self.window_sec = window_sec
        self.backend = backend or InMemoryBackend()
        self.clock = clock

    def allow(self, key: str) -> RateLimitDecision:
        """Attempt to admit one request under the trailing window quota."""
        return self.backend.consume_sliding_window(
            key=key,
            limit=self.limit,
            window_sec=self.window_sec,
            now=self.clock(),
        )
