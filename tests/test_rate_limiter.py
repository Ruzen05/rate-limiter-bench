"""Tests for Token Bucket, Sliding Window, Redis script adapter, benchmarks, and API."""

from __future__ import annotations

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from rate_limiter_bench.backends import InMemoryBackend, RedisBackend
from rate_limiter_bench.benchmark import compare_algorithms
from rate_limiter_bench.cli import app as cli_app
from rate_limiter_bench.limiters import SlidingWindowLimiter, TokenBucketLimiter
from rate_limiter_bench.web import create_app


class _FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.t = start

    def __call__(self) -> float:
        return self.t


class _FakeRedisClient:
    """In-process simulator for Redis `register_script` calls."""

    def __init__(self) -> None:
        self._mem = InMemoryBackend()

    def register_script(self, script: str) -> object:
        is_tb = "HMGET" in script

        def _exec(keys: list[str], args: list[object]) -> list[object]:
            key = keys[0]
            if is_tb:
                dec = self._mem.consume_token_bucket(
                    key, int(args[0]), float(args[1]), float(args[2]), int(args[3])
                )
            else:
                dec = self._mem.consume_sliding_window(
                    key, int(args[0]), float(args[1]), float(args[2])
                )
            return [1 if dec.allowed else 0, dec.remaining, str(dec.retry_after_sec)]

        return _exec


def test_token_bucket_refill_and_sliding_window_expiry() -> None:
    clock = _FakeClock()
    tb = TokenBucketLimiter(capacity=2, refill_per_sec=1.0, clock=clock)
    assert tb.allow("u1").allowed is True
    assert tb.allow("u1").allowed is True
    blocked = tb.allow("u1")
    assert blocked.allowed is False
    assert blocked.retry_after_sec > 0.0

    clock.t += 1.5
    assert tb.allow("u1").allowed is True

    sw_clock = _FakeClock(start=2000.0)
    sw = SlidingWindowLimiter(limit=2, window_sec=10.0, clock=sw_clock)
    assert sw.allow("u2").allowed is True
    sw_clock.t += 4.0
    assert sw.allow("u2").allowed is True
    assert sw.allow("u2").allowed is False
    sw_clock.t += 7.0  # first request expired (>10s ago)
    assert sw.allow("u2").allowed is True


def test_redis_backend_benchmark_and_fastapi() -> None:
    backend = RedisBackend(_FakeRedisClient())
    tb = TokenBucketLimiter(capacity=1, refill_per_sec=1.0, backend=backend)
    assert tb.allow("k1").allowed is True
    assert tb.allow("k1").allowed is False

    bench = compare_algorithms(iterations=300, capacity=10)
    assert len(bench) == 2
    assert all(b.ops_per_sec > 0 for b in bench)

    runner = CliRunner()
    res = runner.invoke(cli_app, ["benchmark", "--iterations", "200", "--capacity", "5"])
    assert res.exit_code == 0, res.output

    client = TestClient(create_app(capacity=2, refill_per_sec=0.01))
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/ping").status_code == 200
    assert client.get("/api/ping").status_code == 200
    r3 = client.get("/api/ping")
    assert r3.status_code == 429
    assert "Retry-After" in r3.headers
