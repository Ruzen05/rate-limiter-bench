"""In-memory and Redis Lua storage backends for rate limiters."""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Protocol

from rate_limiter_bench.models import RateLimitDecision

TOKEN_BUCKET_LUA = """
local key = KEYS[1]
local capacity = tonumber(ARGV[1])
local refill_rate = tonumber(ARGV[2])
local now = tonumber(ARGV[3])
local cost = tonumber(ARGV[4])

local data = redis.call('HMGET', key, 'tokens', 'ts')
local tokens = tonumber(data[1])
local last_ts = tonumber(data[2])
if tokens == nil then
    tokens = capacity
    last_ts = now
else
    local elapsed = math.max(0, now - last_ts)
    tokens = math.min(capacity, tokens + elapsed * refill_rate)
    last_ts = now
end

local allowed = 0
local retry_after = 0
if tokens >= cost then
    tokens = tokens - cost
    allowed = 1
else
    retry_after = (cost - tokens) / math.max(refill_rate, 0.0001)
end
redis.call('HMSET', key, 'tokens', tokens, 'ts', last_ts)
redis.call('EXPIRE', key, math.ceil(capacity / math.max(refill_rate, 0.0001)) + 5)
return {allowed, math.floor(tokens), tostring(retry_after)}
"""

SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local limit = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local now = tonumber(ARGV[3])
local member = ARGV[4]

redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window)
local count = redis.call('ZCARD', key)
if count < limit then
    redis.call('ZADD', key, now, member)
    redis.call('EXPIRE', key, math.ceil(window) + 5)
    return {1, limit - count - 1, '0'}
end
local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
local retry_after = 0
if oldest[2] then
    retry_after = math.max(0, tonumber(oldest[2]) + window - now)
end
return {0, 0, tostring(retry_after)}
"""


class RateBackend(Protocol):
    """Protocol implemented by rate limiter state stores."""

    name: str

    def consume_token_bucket(
        self, key: str, capacity: int, refill_rate: float, now: float, cost: int = 1
    ) -> RateLimitDecision: ...

    def consume_sliding_window(
        self, key: str, limit: int, window_sec: float, now: float
    ) -> RateLimitDecision: ...


class InMemoryBackend:
    """Thread-safe in-process rate limiter store using a mutex lock."""

    name = "in-memory"

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, tuple[float, float]] = {}
        self._windows: dict[str, deque[float]] = {}

    def consume_token_bucket(
        self, key: str, capacity: int, refill_rate: float, now: float, cost: int = 1
    ) -> RateLimitDecision:
        with self._lock:
            tokens, last_ts = self._buckets.get(key, (float(capacity), now))
            elapsed = max(0.0, now - last_ts)
            tokens = min(float(capacity), tokens + elapsed * refill_rate)
            if tokens >= cost:
                tokens -= cost
                self._buckets[key] = (tokens, now)
                return RateLimitDecision(
                    allowed=True, remaining=int(tokens), limit=capacity, retry_after_sec=0.0
                )
            self._buckets[key] = (tokens, now)
            retry = (cost - tokens) / max(refill_rate, 1e-6)
            return RateLimitDecision(
                allowed=False,
                remaining=int(tokens),
                limit=capacity,
                retry_after_sec=round(retry, 3),
            )

    def consume_sliding_window(
        self, key: str, limit: int, window_sec: float, now: float
    ) -> RateLimitDecision:
        with self._lock:
            q = self._windows.setdefault(key, deque())
            cutoff = now - window_sec
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) < limit:
                q.append(now)
                return RateLimitDecision(
                    allowed=True,
                    remaining=limit - len(q),
                    limit=limit,
                    retry_after_sec=0.0,
                )
            retry = max(0.0, (q[0] + window_sec) - now) if q else window_sec
            return RateLimitDecision(
                allowed=False, remaining=0, limit=limit, retry_after_sec=round(retry, 3)
            )


class RedisClientProtocol(Protocol):
    """Minimal Redis client interface needed by `RedisBackend`."""

    def register_script(self, script: str) -> object: ...


class RedisBackend:
    """Atomic Redis Lua-script backend (compatible with `redis.Redis` or test stubs)."""

    name = "redis"

    def __init__(self, client: RedisClientProtocol, prefix: str = "rl") -> None:
        self.client = client
        self.prefix = prefix
        self._tb_script = client.register_script(TOKEN_BUCKET_LUA)
        self._sw_script = client.register_script(SLIDING_WINDOW_LUA)
        self._seq = 0

    def consume_token_bucket(
        self, key: str, capacity: int, refill_rate: float, now: float, cost: int = 1
    ) -> RateLimitDecision:
        res = self._tb_script(  # type: ignore[operator]
            keys=[f"{self.prefix}:tb:{key}"],
            args=[capacity, refill_rate, now, cost],
        )
        allowed = bool(int(res[0]))
        remaining = max(0, int(res[1]))
        retry = round(float(res[2]), 3)
        return RateLimitDecision(
            allowed=allowed, remaining=remaining, limit=capacity, retry_after_sec=retry
        )

    def consume_sliding_window(
        self, key: str, limit: int, window_sec: float, now: float
    ) -> RateLimitDecision:
        self._seq += 1
        member = f"{time.monotonic_ns()}:{self._seq}"
        res = self._sw_script(  # type: ignore[operator]
            keys=[f"{self.prefix}:sw:{key}"],
            args=[limit, window_sec, now, member],
        )
        allowed = bool(int(res[0]))
        remaining = max(0, int(res[1]))
        retry = round(float(res[2]), 3)
        return RateLimitDecision(
            allowed=allowed, remaining=remaining, limit=limit, retry_after_sec=retry
        )
