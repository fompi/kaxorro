"""HTTP utilities with retry and exponential backoff.

This module provides retry functionality for HTTP requests that may
fail due to transient errors (rate limiting, server errors, etc.).

The retry mechanism uses exponential backoff with optional jitter
to prevent thundering herd problems when multiple clients retry
simultaneously.

Features:
    - Configurable retry count and delays
    - Exponential backoff with optional jitter
    - Selective retry based on HTTP status codes
    - Pre-configured settings for common scenarios

Requires Python 3.14+.

Example:
    >>> from kaxorro.http import with_retry, RetryConfig
    >>> @with_retry(RetryConfig(max_retries=3))
    ... def fetch_data():
    ...     # Code that may raise APIError
    ...     pass

Backoff Formula:
    delay = min(base_delay * (exponential_base ** attempt), max_delay)

    With jitter (default):
    delay = delay * random(0.5, 1.5)
"""

import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import wraps
from typing import TypeVar

from .debug import debug_log
from .exceptions import APIError

T = TypeVar("T")
"""Type variable for generic return type preservation in decorators."""

# Default HTTP status codes that should trigger a retry
DEFAULT_RETRY_STATUS_CODES: set[int] = {429, 500, 502, 503, 504}
"""HTTP status codes that warrant automatic retry.

- 429: Too Many Requests (rate limited)
- 500: Internal Server Error
- 502: Bad Gateway
- 503: Service Unavailable
- 504: Gateway Timeout
"""


@dataclass
class RetryConfig:
    """Configuration for retry behavior with exponential backoff.

    Attributes:
        max_retries: Maximum number of retry attempts (default: 3).
                     Set to 0 to disable retries.
        base_delay: Initial delay in seconds before first retry (default: 1.0).
        max_delay: Maximum delay cap in seconds (default: 30.0).
        exponential_base: Multiplier for exponential growth (default: 2.0).
        jitter: If True, randomize delay by ±50% to avoid thundering herd.
        retry_on_status: Set of HTTP status codes that trigger retry.

    Example:
        >>> config = RetryConfig(max_retries=5, base_delay=0.5)
        >>> config.max_retries
        5

        >>> # Aggressive retry for critical operations
        >>> config = RetryConfig(max_retries=10, base_delay=0.1, max_delay=60.0)
    """

    max_retries: int = 3
    base_delay: float = 1.0
    max_delay: float = 30.0
    exponential_base: float = 2.0
    jitter: bool = True
    retry_on_status: set[int] = field(default_factory=lambda: DEFAULT_RETRY_STATUS_CODES.copy())


def calculate_backoff(attempt: int, config: RetryConfig) -> float:
    """Calculate delay for a retry attempt using exponential backoff.

    Uses the formula: delay = base_delay * (exponential_base ** attempt)
    The result is capped at max_delay. If jitter is enabled, the delay
    is randomized by multiplying with a factor between 0.5 and 1.5.

    Args:
        attempt: Zero-indexed attempt number (0 = first retry).
        config: RetryConfig with backoff parameters.

    Returns:
        Delay in seconds before the next retry attempt.

    Example:
        >>> config = RetryConfig(base_delay=1.0, exponential_base=2.0, jitter=False)
        >>> calculate_backoff(0, config)  # First retry
        1.0
        >>> calculate_backoff(1, config)  # Second retry
        2.0
        >>> calculate_backoff(2, config)  # Third retry
        4.0
    """
    delay = config.base_delay * (config.exponential_base ** attempt)
    delay = min(delay, config.max_delay)
    if config.jitter:
        delay = delay * (0.5 + random.random())
    return delay


def with_retry(config: RetryConfig | None = None):
    """Decorator to add retry behavior to functions that may raise APIError.

    Wraps a function to automatically retry on failure when the error
    has a status code in the configured retry set. Uses exponential
    backoff between retries.

    Args:
        config: Optional RetryConfig. Uses default config if not specified.

    Returns:
        Decorator function that wraps the target function.

    Raises:
        APIError: Re-raised after all retries are exhausted, or if the
                  status code is not in the retry set.

    Example:
        >>> from kaxorro.http import with_retry, RetryConfig
        >>> @with_retry()
        ... def fetch_users():
        ...     # This will retry up to 3 times on 429/5xx errors
        ...     response = requests.get("https://api.example.com/users")
        ...     if response.status_code >= 400:
        ...         raise APIError("Failed", status_code=response.status_code)
        ...     return response.json()

        >>> # Custom retry configuration
        >>> @with_retry(RetryConfig(max_retries=5, base_delay=0.5))
        ... def fetch_critical_data():
        ...     pass
    """
    cfg = config or RetryConfig()

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            last_exception: Exception | None = None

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


# Pre-configured retry settings for common scenarios

DEFAULT_RETRY = RetryConfig(max_retries=3)
"""Default retry configuration: 3 retries with standard backoff."""

NO_RETRY = RetryConfig(max_retries=0)
"""No retry configuration: fail immediately on any error."""

AGGRESSIVE_RETRY = RetryConfig(max_retries=5, base_delay=0.5)
"""Aggressive retry: 5 retries with faster initial backoff."""
