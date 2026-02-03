"""Tests for HTTP utilities with retry and backoff."""

import pytest
from unittest.mock import patch, MagicMock

from kaxorro.http import (
    RetryConfig,
    calculate_backoff,
    with_retry,
    DEFAULT_RETRY,
    NO_RETRY,
    AGGRESSIVE_RETRY,
    DEFAULT_RETRY_STATUS_CODES,
)
from kaxorro.exceptions import APIError


class TestRetryConfig:
    """Tests for RetryConfig dataclass."""

    def test_default_values(self):
        config = RetryConfig()
        assert config.max_retries == 3
        assert config.base_delay == 1.0
        assert config.max_delay == 30.0
        assert config.exponential_base == 2.0
        assert config.jitter is True
        assert config.retry_on_status == DEFAULT_RETRY_STATUS_CODES

    def test_custom_values(self):
        config = RetryConfig(
            max_retries=5,
            base_delay=0.5,
            retry_on_status={500, 503},
        )
        assert config.max_retries == 5
        assert config.base_delay == 0.5
        assert config.retry_on_status == {500, 503}

    def test_default_retry_status_codes(self):
        # Each instance should have its own copy
        config1 = RetryConfig()
        config2 = RetryConfig()

        config1.retry_on_status.add(418)
        assert 418 not in config2.retry_on_status


class TestCalculateBackoff:
    """Tests for backoff calculation."""

    def test_exponential_growth(self):
        config = RetryConfig(base_delay=1.0, exponential_base=2.0, jitter=False)

        assert calculate_backoff(0, config) == 1.0
        assert calculate_backoff(1, config) == 2.0
        assert calculate_backoff(2, config) == 4.0
        assert calculate_backoff(3, config) == 8.0

    def test_max_delay_cap(self):
        config = RetryConfig(base_delay=10.0, max_delay=15.0, jitter=False)

        # Should be capped at max_delay
        assert calculate_backoff(5, config) == 15.0

    def test_jitter_varies_delay(self):
        config = RetryConfig(base_delay=1.0, jitter=True)

        delays = [calculate_backoff(0, config) for _ in range(10)]

        # With jitter, delays should vary
        assert len(set(delays)) > 1


class TestWithRetry:
    """Tests for retry decorator."""

    def test_success_no_retry(self):
        call_count = 0

        @with_retry()
        def successful_func():
            nonlocal call_count
            call_count += 1
            return "success"

        result = successful_func()
        assert result == "success"
        assert call_count == 1

    def test_retry_on_retryable_status(self):
        call_count = 0

        @with_retry(RetryConfig(max_retries=3, base_delay=0.01))
        def failing_func():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise APIError("Rate limited", status_code=429)
            return "success"

        result = failing_func()
        assert result == "success"
        assert call_count == 3

    def test_no_retry_on_non_retryable_status(self):
        call_count = 0

        @with_retry(RetryConfig(max_retries=3, base_delay=0.01))
        def auth_error_func():
            nonlocal call_count
            call_count += 1
            raise APIError("Unauthorized", status_code=401)

        with pytest.raises(APIError) as exc_info:
            auth_error_func()

        assert exc_info.value.status_code == 401
        assert call_count == 1  # No retries for 401

    def test_max_retries_exceeded(self):
        call_count = 0

        @with_retry(RetryConfig(max_retries=2, base_delay=0.01))
        def always_failing():
            nonlocal call_count
            call_count += 1
            raise APIError("Server error", status_code=500)

        with pytest.raises(APIError):
            always_failing()

        assert call_count == 3  # Initial + 2 retries

    def test_no_retry_config(self):
        call_count = 0

        @with_retry(NO_RETRY)
        def failing_func():
            nonlocal call_count
            call_count += 1
            raise APIError("Error", status_code=500)

        with pytest.raises(APIError):
            failing_func()

        assert call_count == 1


class TestPresetConfigs:
    """Tests for preset retry configurations."""

    def test_default_retry(self):
        assert DEFAULT_RETRY.max_retries == 3

    def test_no_retry(self):
        assert NO_RETRY.max_retries == 0

    def test_aggressive_retry(self):
        assert AGGRESSIVE_RETRY.max_retries == 5
        assert AGGRESSIVE_RETRY.base_delay == 0.5
