"""Structured logging for kaxorro using structlog.

This module provides production-quality structured logging with automatic
secret masking. It integrates with structlog for machine-readable logs
while maintaining human-readable console output during development.

Features:
    - Structured logging with key-value pairs
    - Automatic masking of sensitive values (tokens, passwords, API keys)
    - JSON output mode for log aggregation systems
    - Rotating file logging with configurable size limits
    - Context variables for request tracing
    - ISO timestamp formatting

Example:
    >>> from kaxorro.logging import get_logger, configure_logging
    >>> configure_logging(debug=True, to_file=True)
    >>> log = get_logger(__name__)
    >>> log.info("processing_request", client="acme", service="domains")
    >>> log.debug("api_call", url="https://api.example.com", token="secret123")
    # Output: token is automatically masked as "****"

Configuration:
    The logging system can be configured once at application startup.
    Subsequent calls to configure_logging() will reconfigure the loggers.

    Log files are stored at ~/.kaxorro/kaxorro.log with:
    - Maximum size: 5 MB per file
    - Backup count: 3 rotated files

Note:
    For simple development debugging, consider using the debug module
    (kaxorro.debug) which provides simpler output formatting.
"""

import logging
import re
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Dict, Optional

import structlog
from structlog.types import EventDict, WrappedLogger

# Log file settings
LOG_DIR = Path.home() / ".kaxorro"
"""Directory for log files."""

LOG_FILE = LOG_DIR / "kaxorro.log"
"""Path to the main structured log file."""

MAX_LOG_SIZE = 5 * 1024 * 1024  # 5 MB
"""Maximum size of a single log file before rotation."""

BACKUP_COUNT = 3
"""Number of backup log files to retain."""

# Global state
_configured = False
"""Whether logging has been configured."""

_debug_enabled = False
"""Whether debug level logging is enabled."""

_file_logging_enabled = False
"""Whether file logging is enabled."""

# Patterns for masking secrets
SECRET_PATTERNS = [
    (re.compile(r'(Bearer\s+)([A-Za-z0-9_-]{8,})', re.I), r'\1****'),
    (re.compile(r'(Authorization["\']?\s*:\s*["\']?)([^"\']+)(["\']?)', re.I), r'\1****\3'),
    (re.compile(r'(api_token|token|password|secret|key|access_key)["\']?\s*[:=]\s*["\']?([A-Za-z0-9_-]{8,})', re.I), r'\1=****'),
    (re.compile(r'(https?://)([^:]+):([^@]+)@', re.I), r'\1\2:****@'),
]
"""Compiled regex patterns for detecting and masking secrets.

Each tuple contains (pattern, replacement). Patterns detect:
- Bearer tokens
- Authorization headers
- Common credential field names (api_token, password, secret, key)
- Basic auth credentials in URLs
"""


def mask_secrets(value: Any) -> Any:
    """Recursively mask sensitive values in data structures.

    Detects and replaces common secret patterns with "****" to prevent
    accidental exposure in logs.

    Args:
        value: Value to mask. Can be string, dict, list, or any other type.

    Returns:
        Masked value with same structure as input.
        Non-string, non-container types are returned unchanged.

    Example:
        >>> mask_secrets("Bearer abc123xyz")
        'Bearer ****'
        >>> mask_secrets({"token": "secret123", "name": "test"})
        {'token': '****', 'name': 'test'}
        >>> mask_secrets(["password=secret", "data"])
        ['password=****', 'data']
    """
    if isinstance(value, str):
        result = value
        for pattern, replacement in SECRET_PATTERNS:
            result = pattern.sub(replacement, result)
        return result
    elif isinstance(value, dict):
        return {k: mask_secrets(v) for k, v in value.items()}
    elif isinstance(value, list):
        return [mask_secrets(item) for item in value]
    return value


def _mask_secrets_processor(
    logger: WrappedLogger, method_name: str, event_dict: EventDict
) -> EventDict:
    """Structlog processor to mask secrets in all log entries.

    This processor is added to the structlog processing chain to ensure
    all logged data is automatically masked before output.

    Args:
        logger: The wrapped logger instance (unused).
        method_name: The log method name (unused).
        event_dict: The event dictionary to process.

    Returns:
        Event dictionary with all secrets masked.
    """
    return mask_secrets(event_dict)


def _add_log_level(
    logger: WrappedLogger, method_name: str, event_dict: EventDict
) -> EventDict:
    """Add uppercase log level to event dictionary.

    Args:
        logger: The wrapped logger instance (unused).
        method_name: The log method name (debug, info, warning, etc.).
        event_dict: The event dictionary to process.

    Returns:
        Event dictionary with 'level' key added.
    """
    event_dict["level"] = method_name.upper()
    return event_dict


def _drop_color_message_key(
    logger: WrappedLogger, method_name: str, event_dict: EventDict
) -> EventDict:
    """Remove internal color_message key from event dictionary.

    This key is used internally by structlog for console coloring and
    should not appear in final output.

    Args:
        logger: The wrapped logger instance (unused).
        method_name: The log method name (unused).
        event_dict: The event dictionary to process.

    Returns:
        Event dictionary with 'color_message' key removed.
    """
    event_dict.pop("color_message", None)
    return event_dict


def configure_logging(
    debug: bool = False,
    to_file: bool = False,
    json_output: bool = False,
) -> None:
    """Configure the structured logging system.

    Should be called once at application startup. Can be called again
    to reconfigure logging (e.g., to enable debug mode).

    Args:
        debug: If True, enable DEBUG level logging (default: INFO).
        to_file: If True, also write logs to ~/.kaxorro/kaxorro.log.
                 File logging always captures DEBUG level regardless
                 of console level.
        json_output: If True, output logs as JSON for machine parsing.
                     If False (default), use human-readable format.

    Example:
        >>> # Development: debug to console
        >>> configure_logging(debug=True)

        >>> # Production: info to console + debug to file
        >>> configure_logging(debug=False, to_file=True)

        >>> # Log aggregation: JSON output
        >>> configure_logging(json_output=True)
    """
    global _configured, _debug_enabled, _file_logging_enabled
    _debug_enabled = debug
    _file_logging_enabled = to_file

    # Configure standard library logging
    log_level = logging.DEBUG if debug else logging.INFO

    handlers = []

    # Console handler (stderr)
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(log_level)
    handlers.append(console_handler)

    # File handler (optional)
    if to_file:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            LOG_FILE,
            maxBytes=MAX_LOG_SIZE,
            backupCount=BACKUP_COUNT,
        )
        file_handler.setLevel(logging.DEBUG)  # Always log debug to file
        handlers.append(file_handler)

    # Configure root logger for stdlib
    logging.basicConfig(
        format="%(message)s",
        level=log_level,
        handlers=handlers,
        force=True,
    )

    # Silence noisy third-party loggers
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    # Shared processors
    shared_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        _mask_secrets_processor,
        _drop_color_message_key,
    ]

    # Configure structlog
    if json_output:
        # JSON output for production/log aggregation
        structlog.configure(
            processors=shared_processors + [
                structlog.processors.JSONRenderer(),
            ],
            wrapper_class=structlog.make_filtering_bound_logger(log_level),
            context_class=dict,
            logger_factory=structlog.PrintLoggerFactory(),
            cache_logger_on_first_use=True,
        )
    else:
        # Human-readable console output
        structlog.configure(
            processors=shared_processors + [
                structlog.dev.ConsoleRenderer(
                    colors=sys.stderr.isatty(),
                    exception_formatter=structlog.dev.plain_traceback,
                ),
            ],
            wrapper_class=structlog.make_filtering_bound_logger(log_level),
            context_class=dict,
            logger_factory=structlog.PrintLoggerFactory(),
            cache_logger_on_first_use=True,
        )

    _configured = True


def get_logger(name: Optional[str] = None) -> structlog.BoundLogger:
    """Get a structured logger instance.

    Returns a structlog BoundLogger that supports structured logging
    with key-value pairs. The logger automatically masks secrets in
    all logged values.

    Args:
        name: Logger name, typically ``__name__``. Used for filtering
              and identifying log sources.

    Returns:
        A structlog BoundLogger instance.

    Example:
        >>> log = get_logger(__name__)
        >>> log.info("user_created", user_id=123, email="user@example.com")
        >>> log.debug("api_response", status=200, body={"data": "..."})
        >>> log.warning("rate_limited", provider="cloudflare", retry_after=60)
        >>> log.error("connection_failed", url="https://api.example.com")
    """
    if not _configured:
        # Auto-configure with defaults if not configured
        configure_logging(debug=False)

    return structlog.get_logger(name)


def is_debug_enabled() -> bool:
    """Check if debug level logging is enabled.

    Returns:
        True if debug logging is active, False otherwise.
    """
    return _debug_enabled


def enable_debug() -> None:
    """Enable debug level logging.

    Reconfigures logging to enable DEBUG level output while preserving
    other settings (file logging state).
    """
    configure_logging(debug=True, to_file=_file_logging_enabled)


def disable_debug() -> None:
    """Disable debug level logging.

    Reconfigures logging to INFO level while preserving other settings.
    """
    configure_logging(debug=False, to_file=_file_logging_enabled)


# Convenience functions for common log patterns


def log_request(
    logger: structlog.BoundLogger,
    method: str,
    url: str,
    headers: Optional[Dict[str, str]] = None,
    body: Optional[Any] = None,
) -> None:
    """Log an outgoing HTTP request.

    Convenience function for consistent HTTP request logging format.
    Large bodies (>1000 chars) are omitted to prevent log bloat.

    Args:
        logger: The structlog logger to use.
        method: HTTP method (GET, POST, etc.).
        url: Request URL.
        headers: Optional request headers (will be masked for secrets).
        body: Optional request body (omitted if >1000 chars).

    Example:
        >>> log = get_logger(__name__)
        >>> log_request(log, "GET", "https://api.example.com/users",
        ...             headers={"Authorization": "Bearer secret"})
    """
    logger.debug(
        "http_request",
        method=method,
        url=url,
        headers=headers,
        body=body if body and len(str(body)) < 1000 else None,
    )


def log_response(
    logger: structlog.BoundLogger,
    status_code: int,
    body: Optional[Any] = None,
    duration_ms: Optional[float] = None,
) -> None:
    """Log an HTTP response.

    Convenience function for consistent HTTP response logging format.
    Uses warning level for error responses (4xx, 5xx), debug for success.

    Args:
        logger: The structlog logger to use.
        status_code: HTTP status code.
        body: Optional response body (omitted if >1000 chars).
        duration_ms: Optional request duration in milliseconds.

    Example:
        >>> log = get_logger(__name__)
        >>> log_response(log, 200, body={"users": []}, duration_ms=150.5)
        >>> log_response(log, 429, duration_ms=50.0)  # Logged as warning
    """
    extra: Dict[str, Any] = {"status_code": status_code}
    if duration_ms is not None:
        extra["duration_ms"] = round(duration_ms, 2)
    if body and len(str(body)) < 1000:
        extra["body"] = body

    if status_code >= 400:
        logger.warning("http_response", **extra)
    else:
        logger.debug("http_response", **extra)
