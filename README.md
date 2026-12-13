# Rate Limiter Library & Benchmark Suite

[![CI](https://github.com/Ruzen05/rate-limiter-bench/actions/workflows/ci.yml/badge.svg)](https://github.com/Ruzen05/rate-limiter-bench/actions/workflows/ci.yml)

Production-ready Python rate-limiting library implementing **Token Bucket** and **Sliding Window** algorithms across **In-Memory** (thread-safe mutex) and **Redis** (atomic Lua scripts) backends, paired with an HTTP middleware demo and p95 latency benchmark harness.

## Architecture

```mermaid
flowchart LR
    Caller[App / FastAPI Middleware] --> Limiter[TokenBucketLimiter / SlidingWindowLimiter]
    Limiter --> Mem[InMemoryBackend Thread Lock]
    Limiter --> Redis[RedisBackend Atomic Lua]
    Bench[Benchmark Harness] --> Limiter
```

## Quickstart

```bash
uv sync --dev
uv run rate-bench benchmark --iterations 5000 --capacity 20
uv run rate-bench simulate --limit 3 --requests 5
```

## Development

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest -v
```

## License

MIT
