"""Debug logging for kaxorro."""

import logging
import re
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Optional

from rich.console import Console

# Global debug state
_debug_enabled = False
_console = Console(stderr=True)
_file_handler: Optional[RotatingFileHandler] = None

# Log file settings
LOG_DIR = Path.home() / ".kaxorro"
LOG_FILE = LOG_DIR / "debug.log"
MAX_LOG_SIZE = 5 * 1024 * 1024  # 5 MB
BACKUP_COUNT = 3


def enable_debug(to_file: bool = False) -> None:
    """Enable debug logging, optionally also to file."""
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
    """Write message to log file if enabled."""
    if _file_handler:
        record = logging.LogRecord(
            "kaxorro", logging.DEBUG, "", 0, message, None, None
        )
        _file_handler.emit(record)


def is_debug() -> bool:
    """Check if debug is enabled."""
    return _debug_enabled


def mask_secrets(text: str) -> str:
    """Mask sensitive values in text."""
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
    """Log a debug message if debug is enabled."""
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
    """Log an HTTP request."""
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
    """Log an HTTP response."""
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
