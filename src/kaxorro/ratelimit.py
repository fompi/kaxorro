"""Rate limiting for API calls.

This module provides rate limiting functionality using the Token Bucket
algorithm. It allows controlling the rate of API requests to avoid
exceeding provider limits.

The Token Bucket algorithm allows bursts of requests up to `burst_size`,
while maintaining a sustained rate of `requests_per_second`.

Example:
    >>> from kaxorro.ratelimit import get_rate_limiter, RateLimitConfig
    >>> limiter = get_rate_limiter()
    >>> limiter.configure("cloudflare", RateLimitConfig(requests_per_second=5))
    >>> limiter.acquire("cloudflare")  # Blocks if rate limited
    True

Thread Safety:
    All classes in this module are thread-safe and can be used from
    multiple threads concurrently.
"""

import time
from dataclasses import dataclass
from threading import Lock
from typing import Dict, Optional

from .logging import get_logger

log = get_logger(__name__)


@dataclass
class RateLimitConfig:
    """Configuration for rate limiting.

    Attributes:
        requests_per_second: Maximum sustained request rate.
        burst_size: Maximum burst size (token bucket capacity).
        enabled: Whether rate limiting is enabled.

    Raises:
        ValueError: If requests_per_second or burst_size is not positive.

    Example:
        >>> config = RateLimitConfig(
        ...     requests_per_second=5.0,
        ...     burst_size=10,
        ...     enabled=True
        ... )
    """

    requests_per_second: float = 10.0  # Max requests per second
    burst_size: int = 20  # Max burst size (token bucket capacity)
    enabled: bool = True

    def __post_init__(self) -> None:
        """Validate configuration values."""
        if self.requests_per_second <= 0:
            raise ValueError("requests_per_second must be positive")
        if self.burst_size <= 0:
            raise ValueError("burst_size must be positive")


class TokenBucket:
    """Token bucket rate limiter (thread-safe).

    Implements the Token Bucket algorithm where tokens are added at a
    constant rate (requests_per_second) up to a maximum (burst_size).
    Each request consumes one token.

    Attributes:
        config: Rate limit configuration.
        tokens: Current number of available tokens.
        last_update: Last time tokens were refilled.

    Example:
        >>> bucket = TokenBucket(RateLimitConfig(requests_per_second=10))
        >>> bucket.acquire()  # Returns True, consumes 1 token
        >>> bucket.available()  # Check available tokens
    """

    def __init__(self, config: RateLimitConfig):
        """Initialize token bucket.

        Args:
            config: Rate limit configuration.
        """
        self.config = config
        self.tokens = float(config.burst_size)
        self.last_update = time.monotonic()
        self._lock = Lock()

    def _refill(self) -> None:
        """Refill tokens based on elapsed time."""
        now = time.monotonic()
        elapsed = now - self.last_update
        self.tokens = min(
            self.config.burst_size,
            self.tokens + elapsed * self.config.requests_per_second
        )
        self.last_update = now

    def acquire(self, tokens: int = 1, block: bool = True) -> bool:
        """
        Acquire tokens from the bucket.

        Args:
            tokens: Number of tokens to acquire
            block: If True, block until tokens are available

        Returns:
            True if tokens were acquired, False otherwise
        """
        if not self.config.enabled:
            return True

        with self._lock:
            self._refill()

            if self.tokens >= tokens:
                self.tokens -= tokens
                return True

            if not block:
                return False

            # Calculate wait time
            needed = tokens - self.tokens
            wait_time = needed / self.config.requests_per_second

            log.debug("rate_limit_wait", wait_seconds=round(wait_time, 3), tokens_needed=tokens)

        # Wait outside the lock
        time.sleep(wait_time)

        # Try again after waiting
        with self._lock:
            self._refill()
            if self.tokens >= tokens:
                self.tokens -= tokens
                return True
            return False

    def available(self) -> float:
        """Get number of available tokens."""
        with self._lock:
            self._refill()
            return self.tokens


class RateLimiter:
    """Rate limiter with per-provider buckets.

    Manages separate rate limit buckets for each provider, allowing
    different rate limits for different APIs. This prevents a slow
    provider from affecting the rate of requests to other providers.

    Attributes:
        default_config: Default configuration for providers without
                       a specific configuration.

    Example:
        >>> limiter = RateLimiter()
        >>> limiter.configure("cloudflare", RateLimitConfig(requests_per_second=5))
        >>> limiter.acquire("cloudflare")  # Uses cloudflare config
        >>> limiter.acquire("hetzner")  # Uses default config
    """

    def __init__(self, default_config: Optional[RateLimitConfig] = None):
        """Initialize rate limiter.

        Args:
            default_config: Default configuration for providers.
                          Uses RateLimitConfig defaults if not specified.
        """
        self.default_config = default_config or RateLimitConfig()
        self._buckets: Dict[str, TokenBucket] = {}
        self._configs: Dict[str, RateLimitConfig] = {}
        self._lock = Lock()

    def configure(self, provider_id: str, config: RateLimitConfig) -> None:
        """Set rate limit configuration for a specific provider.

        Args:
            provider_id: Provider identifier.
            config: Rate limit configuration for this provider.
        """
        with self._lock:
            self._configs[provider_id] = config
            # Reset bucket if exists
            if provider_id in self._buckets:
                self._buckets[provider_id] = TokenBucket(config)

    def _get_bucket(self, provider_id: str) -> TokenBucket:
        """Get or create bucket for provider."""
        with self._lock:
            if provider_id not in self._buckets:
                config = self._configs.get(provider_id, self.default_config)
                self._buckets[provider_id] = TokenBucket(config)
            return self._buckets[provider_id]

    def acquire(self, provider_id: str, tokens: int = 1, block: bool = True) -> bool:
        """Acquire tokens for a provider.

        Args:
            provider_id: Provider identifier.
            tokens: Number of tokens to acquire.
            block: If True, block until tokens are available.

        Returns:
            True if tokens were acquired, False otherwise.
        """
        bucket = self._get_bucket(provider_id)
        return bucket.acquire(tokens, block)

    def available(self, provider_id: str) -> float:
        """Get available tokens for a provider.

        Args:
            provider_id: Provider identifier.

        Returns:
            Number of available tokens.
        """
        bucket = self._get_bucket(provider_id)
        return bucket.available()

    def disable(self, provider_id: Optional[str] = None) -> None:
        """Disable rate limiting for a provider or globally.

        Args:
            provider_id: Provider to disable, or None to disable globally.
        """
        with self._lock:
            if provider_id:
                if provider_id in self._configs:
                    self._configs[provider_id].enabled = False
                else:
                    self._configs[provider_id] = RateLimitConfig(enabled=False)
            else:
                self.default_config.enabled = False

    def enable(self, provider_id: Optional[str] = None) -> None:
        """Enable rate limiting for a provider or globally.

        Args:
            provider_id: Provider to enable, or None to enable globally.
        """
        with self._lock:
            if provider_id:
                if provider_id in self._configs:
                    self._configs[provider_id].enabled = True
            else:
                self.default_config.enabled = True


# Global rate limiter instance
_rate_limiter: Optional[RateLimiter] = None


def get_rate_limiter() -> RateLimiter:
    """Get or create global rate limiter.

    This function provides singleton-like access to the rate limiter.
    The first call creates the instance, subsequent calls return
    the same instance.

    Returns:
        The global RateLimiter instance.

    Example:
        >>> limiter = get_rate_limiter()
        >>> limiter.acquire("cloudflare")
    """
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()
    return _rate_limiter


def init_rate_limiter(config: Optional[RateLimitConfig] = None) -> RateLimiter:
    """Initialize global rate limiter with custom config.

    Unlike get_rate_limiter(), this always creates a new instance,
    replacing any existing one.

    Args:
        config: Default configuration for the rate limiter.

    Returns:
        The new RateLimiter instance.
    """
    global _rate_limiter
    _rate_limiter = RateLimiter(config)
    return _rate_limiter
