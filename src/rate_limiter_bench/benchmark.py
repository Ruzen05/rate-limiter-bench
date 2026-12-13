"""Micro-benchmark harness comparing Token Bucket vs Sliding Window rate limiters."""

from __future__ import annotations

import math
import time

from rate_limiter_bench.backends import InMemoryBackend, RateBackend
from rate_limiter_bench.limiters import SlidingWindowLimiter, TokenBucketLimiter
from rate_limiter_bench.models import BenchmarkResult


def _run_loop(name: str, backend_name: str, iterations: int, fn: object) -> BenchmarkResult:
    latencies_us: list[float] = []
    allowed = 0
    rejected = 0
    t0 = time.perf_counter()
    for i in range(iterations):
        s = time.perf_counter_ns()
        dec = fn(f"user:{i % 100}")  # type: ignore[operator]
        latencies_us.append((time.perf_counter_ns() - s) / 1000.0)
        if dec.allowed:
            allowed += 1
        else:
            rejected += 1
    elapsed_s = max(1e-9, time.perf_counter() - t0)
    latencies_us.sort()
    p95_idx = min(len(latencies_us) - 1, max(0, math.ceil(0.95 * len(latencies_us)) - 1))
    return BenchmarkResult(
        algorithm=name,
        backend=backend_name,
        iterations=iterations,
        allowed_count=allowed,
        rejected_count=rejected,
        elapsed_ms=round(elapsed_s * 1000.0, 2),
        ops_per_sec=round(iterations / elapsed_s, 1),
        p95_latency_us=round(latencies_us[p95_idx], 2),
    )


def compare_algorithms(
    iterations: int = 5000,
    capacity: int = 20,
    backend_factory: type[RateBackend] | None = None,
) -> list[BenchmarkResult]:
    """Benchmark Token Bucket vs Sliding Window over identical key traffic."""
    b1 = backend_factory() if backend_factory else InMemoryBackend()
    b2 = backend_factory() if backend_factory else InMemoryBackend()
    tb = TokenBucketLimiter(capacity=capacity, refill_per_sec=100.0, backend=b1)
    sw = SlidingWindowLimiter(limit=capacity, window_sec=1.0, backend=b2)
    return [
        _run_loop("token_bucket", b1.name, iterations, tb.allow),
        _run_loop("sliding_window", b2.name, iterations, sw.allow),
    ]
