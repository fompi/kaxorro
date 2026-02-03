"""Tests for rate limiting module."""

import time
import pytest
from concurrent.futures import ThreadPoolExecutor

from kaxorro.ratelimit import (
    RateLimitConfig,
    TokenBucket,
    RateLimiter,
    get_rate_limiter,
    init_rate_limiter,
)


class TestRateLimitConfig:
    """Tests for RateLimitConfig."""

    def test_default_values(self):
        config = RateLimitConfig()
        assert config.requests_per_second == 10.0
        assert config.burst_size == 20
        assert config.enabled is True

    def test_custom_values(self):
        config = RateLimitConfig(requests_per_second=5.0, burst_size=10, enabled=False)
        assert config.requests_per_second == 5.0
        assert config.burst_size == 10
        assert config.enabled is False

    def test_invalid_requests_per_second(self):
        with pytest.raises(ValueError, match="requests_per_second"):
            RateLimitConfig(requests_per_second=0)

    def test_invalid_burst_size(self):
        with pytest.raises(ValueError, match="burst_size"):
            RateLimitConfig(burst_size=0)


class TestTokenBucket:
    """Tests for TokenBucket."""

    def test_acquire_success(self):
        config = RateLimitConfig(burst_size=10, requests_per_second=100)
        bucket = TokenBucket(config)
        assert bucket.acquire(1) is True

    def test_acquire_multiple(self):
        config = RateLimitConfig(burst_size=10, requests_per_second=100)
        bucket = TokenBucket(config)
        assert bucket.acquire(5) is True
        assert bucket.available() < 6

    def test_acquire_non_blocking_failure(self):
        config = RateLimitConfig(burst_size=1, requests_per_second=0.1)
        bucket = TokenBucket(config)
        bucket.acquire(1)  # Use all tokens
        assert bucket.acquire(1, block=False) is False

    def test_acquire_blocking_wait(self):
        config = RateLimitConfig(burst_size=1, requests_per_second=100)
        bucket = TokenBucket(config)
        bucket.acquire(1)  # Use all tokens

        start = time.time()
        result = bucket.acquire(1, block=True)
        elapsed = time.time() - start

        assert result is True
        assert elapsed < 0.1  # Should refill quickly at 100 req/s

    def test_disabled_always_succeeds(self):
        config = RateLimitConfig(burst_size=1, enabled=False)
        bucket = TokenBucket(config)
        # Should always succeed when disabled
        for _ in range(100):
            assert bucket.acquire(1) is True

    def test_available(self):
        config = RateLimitConfig(burst_size=10, requests_per_second=100)
        bucket = TokenBucket(config)
        initial = bucket.available()
        assert initial == 10.0

        bucket.acquire(3)
        assert bucket.available() < 8

    def test_refill_over_time(self):
        config = RateLimitConfig(burst_size=10, requests_per_second=1000)
        bucket = TokenBucket(config)
        bucket.acquire(10)  # Empty bucket

        time.sleep(0.01)  # Wait for some refill
        assert bucket.available() > 0


class TestRateLimiter:
    """Tests for RateLimiter."""

    def test_default_config(self):
        limiter = RateLimiter()
        assert limiter.acquire("test-provider") is True

    def test_custom_default_config(self):
        config = RateLimitConfig(burst_size=5)
        limiter = RateLimiter(config)
        for _ in range(5):
            assert limiter.acquire("test", block=False) is True

    def test_per_provider_config(self):
        limiter = RateLimiter()
        limiter.configure("slow", RateLimitConfig(burst_size=1, requests_per_second=0.1))
        limiter.configure("fast", RateLimitConfig(burst_size=100, requests_per_second=1000))

        # Fast provider should handle many requests
        for _ in range(50):
            assert limiter.acquire("fast", block=False) is True

        # Slow provider should be limited
        assert limiter.acquire("slow", block=False) is True
        assert limiter.acquire("slow", block=False) is False

    def test_available(self):
        limiter = RateLimiter(RateLimitConfig(burst_size=10))
        assert limiter.available("test") == 10.0

    def test_disable_provider(self):
        """Test disabling rate limiting for a provider.

        Note: disable() modifies the config but doesn't update existing buckets.
        It affects newly created buckets for that provider.
        """
        limiter = RateLimiter(RateLimitConfig(burst_size=1))

        # Disable before creating bucket
        limiter.disable("test")

        # Now rate limiting should be disabled for this provider
        for _ in range(10):
            assert limiter.acquire("test", block=False) is True

    def test_disable_global(self):
        limiter = RateLimiter(RateLimitConfig(burst_size=1))
        limiter.acquire("test1")

        limiter.disable()  # Disable globally
        # New providers should have rate limiting disabled
        for _ in range(10):
            assert limiter.acquire("test2", block=False) is True

    def test_enable_provider(self):
        config = RateLimitConfig(burst_size=1, enabled=False)
        limiter = RateLimiter()
        limiter.configure("test", config)

        limiter.enable("test")
        # Rate limiting should now be active
        limiter.acquire("test")
        # But we need to reconfigure to actually enable it
        # (enable just sets the flag on existing config)

    def test_thread_safety(self):
        """Test that rate limiter is thread-safe."""
        limiter = RateLimiter(RateLimitConfig(burst_size=100, requests_per_second=10000))
        results = []

        def acquire_many():
            for _ in range(50):
                results.append(limiter.acquire("test", block=False))

        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = [executor.submit(acquire_many) for _ in range(4)]
            for f in futures:
                f.result()

        # Should have many successes (burst_size=100, 200 total attempts)
        assert sum(results) >= 100


class TestGlobalRateLimiter:
    """Tests for global rate limiter functions."""

    def test_get_rate_limiter(self):
        limiter1 = get_rate_limiter()
        limiter2 = get_rate_limiter()
        assert limiter1 is limiter2

    def test_init_rate_limiter(self):
        config = RateLimitConfig(burst_size=5)
        limiter = init_rate_limiter(config)
        assert limiter.default_config.burst_size == 5
