"""Debug logging for kaxorro.

This module provides debug logging functionality for development and
troubleshooting. It includes secret masking to prevent accidental
exposure of sensitive data in logs.

Features:
    - Console debug output with Rich formatting
    - Optional rotating file logging
    - Automatic secret masking in all output
    - HTTP request/response logging helpers

Example:
    >>> from kaxorro.debug import enable_debug, debug_log, is_debug
    >>> enable_debug(to_file=True)
    >>> debug_log("Processing request", {"user": "admin"})
    >>> is_debug()
    True

Configuration:
    Debug logs are written to ~/.kaxorro/debug.log when file logging
    is enabled. Log files rotate at 5MB with 3 backups kept.

Warning:
    This module is intended for development use. For production logging,
    use the structured logging module (kaxorro.logging) instead.
"""

import logging
import re
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Optional

from rich.console import Console

# Global debug state
_debug_enabled = False
"""Whether debug logging is currently enabled."""

_console = Console(stderr=True)
"""Rich console for debug output (writes to stderr)."""

_file_handler: Optional[RotatingFileHandler] = None
"""File handler for rotating log files, if enabled."""

# Log file settings
LOG_DIR = Path.home() / ".kaxorro"
"""Directory for debug log files."""

LOG_FILE = LOG_DIR / "debug.log"
"""Path to the main debug log file."""

MAX_LOG_SIZE = 5 * 1024 * 1024  # 5 MB
"""Maximum size of a single log file before rotation."""

BACKUP_COUNT = 3
"""Number of backup log files to keep."""


def enable_debug(to_file: bool = False) -> None:
    """Enable debug logging.

    Activates debug mode, which causes all debug_log(), debug_request(),
    and debug_response() calls to produce output. Optionally also writes
    logs to a rotating file.

    Args:
        to_file: If True, also write logs to ~/.kaxorro/debug.log.
                 File logging uses rotation (5MB max, 3 backups).

    Example:
        >>> enable_debug()  # Console only
        >>> enable_debug(to_file=True)  # Console + file
    """
    global _debug_enabled, _file_handler
    _debug_enabled = True

    if to_file:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        _file_handler = RotatingFileHandler(
            LOG_FILE,
            maxBytes=MAX_LOG_SIZE,
            backupCount=BACKUP_COUNT,
        )
        _file_handler.setFormatter(
            logging.Formatter("%(asctime)s - %(message)s")
        )


def _log_to_file(message: str) -> None:
    """Write message to log file if file logging is enabled.

    Internal function used by debug_log and other logging functions
    to write to the rotating file handler.

    Args:
        message: The message to write to the log file.
    """
    if _file_handler:
        record = logging.LogRecord(
            "kaxorro", logging.DEBUG, "", 0, message, None, None
        )
        _file_handler.emit(record)


def is_debug() -> bool:
    """Check if debug logging is enabled.

    Returns:
        True if debug mode is active, False otherwise.

    Example:
        >>> is_debug()
        False
        >>> enable_debug()
        >>> is_debug()
        True
    """
    return _debug_enabled


def mask_secrets(text: str) -> str:
    """Mask sensitive values in text to prevent credential exposure.

    Detects and masks common secret patterns including:
    - Bearer tokens
    - Authorization headers
    - API tokens, passwords, secrets, keys
    - Basic auth credentials in URLs

    Args:
        text: The text to scan and mask.

    Returns:
        The text with all detected secrets replaced with "****".

    Example:
        >>> mask_secrets("Bearer abc123xyz")
        'Bearer ****'
        >>> mask_secrets("api_token=secretvalue123")
        'api_token: ****'
        >>> mask_secrets("https://user:password@host.com")
        'https://user:****@host.com'
    """
    # Patterns for common secrets
    patterns = [
        # Bearer tokens
        (r'(Bearer\s+)([A-Za-z0-9_-]{8,})', r'\1****'),
        # Authorization header values
        (r'(Authorization["\']?\s*:\s*["\']?)([^"\']+)(["\']?)', r'\1****\3'),
        # API tokens (long alphanumeric strings)
        (r'(api_token|token|password|secret|key)["\']?\s*[:=]\s*["\']?([A-Za-z0-9_-]{8,})', r'\1: ****'),
        # Basic auth in URLs
        (r'(https?://)([^:]+):([^@]+)@', r'\1\2:****@'),
    ]

    result = text
    for pattern, replacement in patterns:
        result = re.sub(pattern, replacement, result, flags=re.IGNORECASE)

    return result


def debug_log(message: str, data: Optional[Any] = None) -> None:
    """Log a debug message if debug mode is enabled.

    Messages are automatically masked for secrets before output.
    If data is provided, it will be pretty-printed on subsequent lines.

    Args:
        message: The primary debug message.
        data: Optional additional data (dict, list, or other) to log.
              Dicts and lists are formatted as indented JSON.

    Example:
        >>> enable_debug()
        >>> debug_log("Processing user", {"name": "admin", "token": "secret123"})
        [DEBUG] Processing user
          {"name": "admin", "token": ****}
    """
    if not _debug_enabled:
        return

    masked_message = mask_secrets(message)
    _console.print(f"[dim cyan][DEBUG][/dim cyan] {masked_message}")
    _log_to_file(f"[DEBUG] {masked_message}")

    if data is not None:
        if isinstance(data, (dict, list)):
            import json
            data_str = json.dumps(data, indent=2, default=str)
            masked_data = mask_secrets(data_str)
            for line in masked_data.split('\n'):
                _console.print(f"[dim]  {line}[/dim]")
            _log_to_file(f"  {masked_data}")
        else:
            masked_data = mask_secrets(str(data))
            _console.print(f"[dim]  {masked_data}[/dim]")
            _log_to_file(f"  {masked_data}")


def debug_request(method: str, url: str, headers: Optional[dict] = None, body: Optional[Any] = None) -> None:
    """Log an HTTP request for debugging.

    Outputs the request method and URL, with optional headers and body.
    All sensitive values are automatically masked.

    Args:
        method: HTTP method (GET, POST, etc.).
        url: The request URL.
        headers: Optional request headers to log.
        body: Optional request body (dict, list, or string).

    Example:
        >>> enable_debug()
        >>> debug_request("GET", "https://api.example.com/users",
        ...               headers={"Authorization": "Bearer secret"})
        [DEBUG] → GET https://api.example.com/users
          Authorization: ****
    """
    if not _debug_enabled:
        return

    _console.print(f"[dim cyan][DEBUG][/dim cyan] [bold]→ {method} {url}[/bold]")

    if headers:
        for k, v in headers.items():
            masked_v = mask_secrets(f"{k}: {v}")
            _console.print(f"[dim]  {masked_v}[/dim]")

    if body:
        import json
        if isinstance(body, (dict, list)):
            body_str = json.dumps(body, indent=2, default=str)
        else:
            body_str = str(body)
        masked_body = mask_secrets(body_str)
        _console.print(f"[dim]  Body: {masked_body}[/dim]")


def debug_response(status: int, body: Optional[Any] = None, truncate: int = 500) -> None:
    """Log an HTTP response for debugging.

    Outputs the response status code (colored green for success, red for
    errors) and optionally the response body. Large bodies are truncated.

    Args:
        status: HTTP status code.
        body: Optional response body (dict, list, or string).
        truncate: Maximum characters to show from body (default: 500).
                  Bodies longer than this are truncated with "...".

    Example:
        >>> enable_debug()
        >>> debug_response(200, {"users": [{"name": "admin"}]})
        [DEBUG] ← 200
          {"users": [{"name": "admin"}]}
    """
    if not _debug_enabled:
        return

    color = "green" if status < 400 else "red"
    _console.print(f"[dim cyan][DEBUG][/dim cyan] [bold {color}]← {status}[/bold {color}]")

    if body:
        import json
        if isinstance(body, (dict, list)):
            body_str = json.dumps(body, indent=2, default=str)
        else:
            body_str = str(body)

        if len(body_str) > truncate:
            body_str = body_str[:truncate] + "... (truncated)"

        masked_body = mask_secrets(body_str)
        for line in masked_body.split('\n')[:20]:  # Limit lines
            _console.print(f"[dim]  {line}[/dim]")
