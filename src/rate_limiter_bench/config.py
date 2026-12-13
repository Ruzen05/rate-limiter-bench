"""Configuration settings for rate-limiter-bench."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    """Redis URL and rate limiter defaults."""

    redis_url: str
    default_capacity: int
    default_window: float


def load_settings() -> Settings:
    """Load Redis connection string and default rate-limit quotas."""
    load_dotenv()
    return Settings(
        redis_url=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
        default_capacity=int(os.getenv("RATELIMIT_DEFAULT_CAPACITY", "10")),
        default_window=float(os.getenv("RATELIMIT_DEFAULT_WINDOW", "60.0")),
    )
