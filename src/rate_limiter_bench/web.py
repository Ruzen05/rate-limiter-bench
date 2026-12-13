"""FastAPI middleware demo exposing rate-limited endpoints with X-RateLimit headers."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from rate_limiter_bench.backends import InMemoryBackend
from rate_limiter_bench.limiters import TokenBucketLimiter


def create_app(capacity: int = 5, refill_per_sec: float = 1.0) -> FastAPI:
    """Create a FastAPI demo protected by `TokenBucketLimiter`."""
    limiter = TokenBucketLimiter(
        capacity=capacity,
        refill_per_sec=refill_per_sec,
        backend=InMemoryBackend(),
    )
    app = FastAPI(title="Rate Limiter Demo API", version="0.1.0")
    app.state.limiter = limiter

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/ping")
    def ping(request: Request) -> JSONResponse:
        client_key = request.client.host if request.client else "anonymous"
        dec = limiter.allow(client_key)
        headers = {
            "X-RateLimit-Limit": str(dec.limit),
            "X-RateLimit-Remaining": str(dec.remaining),
        }
        if not dec.allowed:
            headers["Retry-After"] = str(dec.retry_after_sec)
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded", "retry_after": dec.retry_after_sec},
                headers=headers,
            )
        return JSONResponse(content={"ok": True, "remaining": dec.remaining}, headers=headers)

    return app
