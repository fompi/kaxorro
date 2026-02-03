"""Tests for structured logging module."""

import pytest
from io import StringIO
from unittest.mock import patch, MagicMock

from kaxorro.logging import (
    mask_secrets,
    configure_logging,
    get_logger,
    is_debug_enabled,
    enable_debug,
    disable_debug,
    log_request,
    log_response,
)


class TestMaskSecrets:
    """Tests for secret masking."""

    def test_mask_bearer_token(self):
        text = "Authorization: Bearer abc123xyz789"
        result = mask_secrets(text)
        assert "abc123xyz789" not in result
        assert "****" in result

    def test_mask_api_token(self):
        text = "api_token: supersecrettoken123"
        result = mask_secrets(text)
        assert "supersecrettoken123" not in result
        assert "****" in result

    def test_mask_password_in_url(self):
        text = "https://user:secretpass@example.com"
        result = mask_secrets(text)
        assert "secretpass" not in result
        assert "****" in result

    def test_mask_dict(self):
        """Test that mask_secrets recursively processes dicts.

        Note: mask_secrets applies patterns to string values, it doesn't
        automatically mask values based on key names. It masks patterns like
        "api_token=value" within strings, not dict values with key "api_token".
        """
        data = {
            "Authorization": "Bearer supersecrettoken123",
            "name": "test",
            "nested": {"url": "https://user:secret@host.com"},
        }
        result = mask_secrets(data)
        # Bearer tokens get masked
        assert "supersecrettoken123" not in str(result)
        # URL passwords get masked
        assert "secret" not in result["nested"]["url"]
        # Non-secret values preserved
        assert result["name"] == "test"

    def test_mask_list(self):
        data = ["token: secrettoken123", "normal text"]
        result = mask_secrets(data)
        assert "secrettoken123" not in str(result)
        assert "normal text" in result

    def test_no_mask_non_secrets(self):
        text = "This is normal text without secrets"
        result = mask_secrets(text)
        assert result == text

    def test_mask_non_string(self):
        # Non-string, non-dict, non-list values pass through
        assert mask_secrets(123) == 123
        assert mask_secrets(None) is None
        assert mask_secrets(True) is True


class TestConfigureLogging:
    """Tests for logging configuration."""

    def test_configure_default(self):
        configure_logging()
        assert not is_debug_enabled()

    def test_configure_debug(self):
        configure_logging(debug=True)
        assert is_debug_enabled()

    def test_configure_with_file(self, tmp_path):
        # Patch the log directory to use temp path
        with patch("kaxorro.logging.LOG_DIR", tmp_path):
            with patch("kaxorro.logging.LOG_FILE", tmp_path / "test.log"):
                configure_logging(debug=True, to_file=True)

    def test_configure_json_output(self):
        configure_logging(json_output=True)
        # Should not raise


class TestGetLogger:
    """Tests for get_logger function."""

    def test_get_logger_default(self):
        logger = get_logger()
        assert logger is not None

    def test_get_logger_named(self):
        logger = get_logger("test.module")
        assert logger is not None

    def test_logger_methods(self):
        configure_logging(debug=True)
        logger = get_logger("test")

        # These should not raise
        logger.debug("test debug message", key="value")
        logger.info("test info message")
        logger.warning("test warning")
        logger.error("test error")


class TestEnableDisableDebug:
    """Tests for enable/disable debug functions."""

    def test_enable_debug(self):
        configure_logging(debug=False)
        assert not is_debug_enabled()

        enable_debug()
        assert is_debug_enabled()

    def test_disable_debug(self):
        configure_logging(debug=True)
        assert is_debug_enabled()

        disable_debug()
        assert not is_debug_enabled()


class TestLogHelpers:
    """Tests for log helper functions."""

    def test_log_request(self):
        configure_logging(debug=True)
        logger = get_logger("test")

        # Should not raise
        log_request(
            logger,
            method="GET",
            url="https://api.example.com/test",
            headers={"Authorization": "Bearer secret"},
            body={"key": "value"},
        )

    def test_log_request_large_body(self):
        configure_logging(debug=True)
        logger = get_logger("test")

        # Large body should be truncated/skipped
        large_body = "x" * 2000
        log_request(logger, method="POST", url="https://api.example.com", body=large_body)

    def test_log_response_success(self):
        configure_logging(debug=True)
        logger = get_logger("test")

        log_response(logger, status_code=200, body={"result": "ok"}, duration_ms=150.5)

    def test_log_response_error(self):
        configure_logging(debug=True)
        logger = get_logger("test")

        log_response(logger, status_code=500, body={"error": "Internal error"})

    def test_log_response_large_body(self):
        configure_logging(debug=True)
        logger = get_logger("test")

        large_body = {"data": "x" * 2000}
        log_response(logger, status_code=200, body=large_body)
