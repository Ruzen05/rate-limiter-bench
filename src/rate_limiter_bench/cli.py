"""Typer CLI for benchmarking and testing rate limiters."""

from __future__ import annotations

from typing import Annotated

import typer
import uvicorn
from rich.console import Console
from rich.table import Table

from rate_limiter_bench.benchmark import compare_algorithms
from rate_limiter_bench.limiters import SlidingWindowLimiter, TokenBucketLimiter
from rate_limiter_bench.web import create_app

app = typer.Typer(help="Benchmark Token Bucket vs Sliding Window rate limiters.")
console = Console()


@app.command("benchmark")
def benchmark_cmd(
    iterations: Annotated[int, typer.Option(help="Requests per algorithm.")] = 5000,
    capacity: Annotated[int, typer.Option(help="Burst limit per key.")] = 20,
) -> None:
    """Compare Token Bucket vs Sliding Window throughput and p95 latency."""
    results = compare_algorithms(iterations=iterations, capacity=capacity)
    table = Table(title=f"Rate Limiter Benchmark ({iterations} reqs, limit={capacity})")
    table.add_column("Algorithm")
    table.add_column("Backend")
    table.add_column("Allowed", justify="right")
    table.add_column("Rejected", justify="right")
    table.add_column("Ops/sec", justify="right")
    table.add_column("P95 (us)", justify="right")
    for r in results:
        table.add_row(
            r.algorithm,
            r.backend,
            str(r.allowed_count),
            str(r.rejected_count),
            f"{r.ops_per_sec:,.1f}",
            f"{r.p95_latency_us:.2f}",
        )
    console.print(table)


@app.command("simulate")
def simulate_cmd(
    algorithm: Annotated[str, typer.Option(help="token_bucket | sliding_window")] = "token_bucket",
    limit: Annotated[int, typer.Option(help="Burst capacity / quota.")] = 3,
    requests: Annotated[int, typer.Option(help="Burst size to fire.")] = 5,
) -> None:
    """Simulate a burst against a single client key."""
    limiter = (
        TokenBucketLimiter(capacity=limit, refill_per_sec=1.0)
        if algorithm == "token_bucket"
        else SlidingWindowLimiter(limit=limit, window_sec=60.0)
    )
    for i in range(1, requests + 1):
        dec = limiter.allow("demo-client")
        console.print(
            f"req #{i}: allowed={dec.allowed} remaining={dec.remaining} "
            f"retry_after={dec.retry_after_sec}s"
        )


@app.command("serve")
def serve_cmd(
    host: Annotated[str, typer.Option(help="Bind host.")] = "127.0.0.1",
    port: Annotated[int, typer.Option(help="Bind port.")] = 8000,
) -> None:
    """Launch rate-limited FastAPI demo server."""
    uvicorn.run(create_app(), host=host, port=port)
