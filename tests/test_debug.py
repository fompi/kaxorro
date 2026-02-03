"""Tests for legacy debug module."""

import pytest
from unittest.mock import patch, MagicMock

from kaxorro.debug import (
    enable_debug,
    is_debug,
    mask_secrets,
    debug_log,
    debug_request,
    debug_response,
)


class TestDebugMaskSecrets:
    """Tests for mask_secrets function in debug module."""

    def test_mask_bearer(self):
        text = "Bearer abcdefghijklmnop"
        result = mask_secrets(text)
        assert "abcdefghijklmnop" not in result
        assert "****" in result

    def test_mask_authorization_header(self):
        text = 'Authorization: "secrettoken123456"'
        result = mask_secrets(text)
        assert "secrettoken123456" not in result

    def test_mask_api_token(self):
        text = "api_token=verysecrettoken123"
        result = mask_secrets(text)
        assert "verysecrettoken123" not in result

    def test_mask_basic_auth_url(self):
        text = "https://user:password123@example.com/api"
        result = mask_secrets(text)
        assert "password123" not in result

    def test_no_mask_short_strings(self):
        # Short strings are not masked (less than 8 chars)
        text = "token=abc"
        result = mask_secrets(text)
        assert result == text


class TestDebugLogging:
    """Tests for debug logging functions."""

    def test_enable_debug(self):
        enable_debug()
        assert is_debug() is True

    def test_debug_log_disabled(self):
        # Reset debug state
        import kaxorro.debug as debug_module
        debug_module._debug_enabled = False

        # Should not output anything when disabled
        with patch.object(debug_module, "_console") as mock_console:
            debug_log("test message")
            mock_console.print.assert_not_called()

    def test_debug_log_enabled(self):
        import kaxorro.debug as debug_module
        debug_module._debug_enabled = True

        with patch.object(debug_module, "_console") as mock_console:
            debug_log("test message")
            mock_console.print.assert_called()

    def test_debug_log_with_dict_data(self):
        import kaxorro.debug as debug_module
        debug_module._debug_enabled = True

        with patch.object(debug_module, "_console") as mock_console:
            debug_log("test message", data={"key": "value"})
            assert mock_console.print.call_count >= 1

    def test_debug_log_with_list_data(self):
        import kaxorro.debug as debug_module
        debug_module._debug_enabled = True

        with patch.object(debug_module, "_console") as mock_console:
            debug_log("test message", data=["item1", "item2"])
            assert mock_console.print.call_count >= 1

    def test_debug_log_with_string_data(self):
        import kaxorro.debug as debug_module
        debug_module._debug_enabled = True

        with patch.object(debug_module, "_console") as mock_console:
            debug_log("test message", data="simple string")
            assert mock_console.print.call_count >= 1


class TestDebugRequest:
    """Tests for debug_request function."""

    def test_debug_request_disabled(self):
        import kaxorro.debug as debug_module
        debug_module._debug_enabled = False

        with patch.object(debug_module, "_console") as mock_console:
            debug_request("GET", "https://api.example.com")
            mock_console.print.assert_not_called()

    def test_debug_request_enabled(self):
        import kaxorro.debug as debug_module
        debug_module._debug_enabled = True

        with patch.object(debug_module, "_console") as mock_console:
            debug_request(
                "POST",
                "https://api.example.com",
                headers={"Authorization": "Bearer secret"},
                body={"data": "test"}
            )
            assert mock_console.print.call_count >= 1

    def test_debug_request_masks_headers(self):
        import kaxorro.debug as debug_module
        debug_module._debug_enabled = True

        output_lines = []

        def capture_print(msg):
            output_lines.append(str(msg))

        with patch.object(debug_module, "_console") as mock_console:
            mock_console.print = capture_print
            debug_request(
                "GET",
                "https://api.example.com",
                headers={"Authorization": "Bearer supersecrettoken123456"}
            )

        full_output = " ".join(output_lines)
        assert "supersecrettoken123456" not in full_output


class TestDebugResponse:
    """Tests for debug_response function."""

    def test_debug_response_disabled(self):
        import kaxorro.debug as debug_module
        debug_module._debug_enabled = False

        with patch.object(debug_module, "_console") as mock_console:
            debug_response(200, {"result": "ok"})
            mock_console.print.assert_not_called()

    def test_debug_response_success(self):
        import kaxorro.debug as debug_module
        debug_module._debug_enabled = True

        with patch.object(debug_module, "_console") as mock_console:
            debug_response(200, {"result": "ok"})
            # Check that green color is used for success
            call_args = str(mock_console.print.call_args_list)
            assert "green" in call_args

    def test_debug_response_error(self):
        import kaxorro.debug as debug_module
        debug_module._debug_enabled = True

        with patch.object(debug_module, "_console") as mock_console:
            debug_response(500, {"error": "Internal error"})
            call_args = str(mock_console.print.call_args_list)
            assert "red" in call_args

    def test_debug_response_truncates_long_body(self):
        import kaxorro.debug as debug_module
        debug_module._debug_enabled = True

        long_body = {"data": "x" * 1000}

        with patch.object(debug_module, "_console") as mock_console:
            debug_response(200, long_body, truncate=100)
            # Should contain truncated indicator
            call_args = str(mock_console.print.call_args_list)
            assert "truncated" in call_args


class TestEnableDebugToFile:
    """Tests for file logging."""

    def test_enable_debug_to_file(self, tmp_path):
        import kaxorro.debug as debug_module

        # Patch the log directory
        debug_module.LOG_DIR = tmp_path
        debug_module.LOG_FILE = tmp_path / "debug.log"
        debug_module._file_handler = None

        enable_debug(to_file=True)

        assert debug_module._file_handler is not None
        assert is_debug() is True

    def test_log_to_file(self, tmp_path):
        import kaxorro.debug as debug_module

        debug_module.LOG_DIR = tmp_path
        debug_module.LOG_FILE = tmp_path / "debug.log"
        debug_module._file_handler = None
        debug_module._debug_enabled = True

        enable_debug(to_file=True)
        debug_log("test file message")

        # File should exist and contain message
        assert debug_module.LOG_FILE.exists()
