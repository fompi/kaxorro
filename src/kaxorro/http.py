"""HTTP utilities with retry and backoff."""

import random
import time
from dataclasses import dataclass
from functools import wraps
from typing import Callable, Optional, Set, TypeVar

from .debug import debug_log
from .exceptions import APIError

T = TypeVar("T")


@dataclass
class RetryConfig:
    """Configuration for retry with exponential backoff."""

    max_retries: int = 3
    base_delay: float = 1.0
    max_delay: float = 30.0
    exponential_base: float = 2.0
    jitter: bool = True
    retry_on_status: Set[int] = None  # type: ignore

    def __post_init__(self):
        if self.retry_on_status is None:
            self.retry_on_status = {429, 500, 502, 503, 504}


def calculate_backoff(attempt: int, config: RetryConfig) -> float:
    """Calculate delay with exponential backoff and optional jitter."""
    delay = config.base_delay * (config.exponential_base ** attempt)
    delay = min(delay, config.max_delay)
    if config.jitter:
        delay = delay * (0.5 + random.random())
    return delay


def with_retry(config: Optional[RetryConfig] = None):
    """Decorator to retry functions that raise APIError with retryable status codes."""
    cfg = config or RetryConfig()

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            last_exception: Optional[Exception] = None

            for attempt in range(cfg.max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except APIError as e:
                    last_exception = e

                    # Don't retry if status code is not in retry set
                    if e.status_code not in cfg.retry_on_status:
                        raise

                    # Don't retry on last attempt
                    if attempt >= cfg.max_retries:
                        raise

                    delay = calculate_backoff(attempt, cfg)
                    debug_log(f"Retry {attempt + 1}/{cfg.max_retries} after {delay:.1f}s (status {e.status_code})")
                    time.sleep(delay)

            # Should not reach here, but just in case
            if last_exception:
                raise last_exception
            raise RuntimeError("Unexpected retry loop exit")

        return wrapper

    return decorator


# Default configs for different scenarios
DEFAULT_RETRY = RetryConfig(max_retries=3)
NO_RETRY = RetryConfig(max_retries=0)
AGGRESSIVE_RETRY = RetryConfig(max_retries=5, base_delay=0.5)
