"""Domain models for rate-limiting decisions and benchmark outputs."""

from __future__ import annotations

from pydantic import BaseModel, Field


class RateLimitDecision(BaseModel):
    """Result of evaluating a single rate-limit check."""

    allowed: bool
    remaining: int = Field(ge=0)
    limit: int = Field(ge=1)
    retry_after_sec: float = Field(ge=0.0)


class BenchmarkResult(BaseModel):
    """Throughput and latency summary for one algorithm/backend pairing."""

    algorithm: str
    backend: str
    iterations: int
    allowed_count: int
    rejected_count: int
    elapsed_ms: float
    ops_per_sec: float
    p95_latency_us: float
