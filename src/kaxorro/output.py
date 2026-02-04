"""Output formatting for kaxorro.

This module handles all output formatting for the CLI, including
tables, JSON, and simple text output. It uses Rich for terminal
formatting and automatically adapts output based on whether stdout
is a terminal or a pipe.

Features:
    - Rich-formatted tables with colored headers
    - JSON output for scripting and piping
    - Simple one-value-per-line output
    - Automatic pipe detection (JSON when piped)
    - No-color mode support
    - Consistent error/success/warning message formatting

Requires Python 3.14+.

Example:
    >>> from kaxorro.output import OutputHandler, print_success, print_error
    >>> handler = OutputHandler(default_columns=["name", "status"])
    >>> handler.output([{"name": "test", "status": "active"}])
    # Prints a formatted table in terminal, JSON when piped

    >>> print_success("Operation completed")
    >>> print_error("Something went wrong")

Output Modes:
    The OutputHandler supports several modes controlled by flags:
    - ``--single/-1``: Single field output, one per line (for scripting)
    - ``--json``: Force JSON output regardless of terminal
    - ``--format``: Specify custom columns to display
    - ``--full``: Show all available columns
    - Default: Show default columns as table (or JSON if piped)

Environment:
    - ``NO_COLOR``: Set to disable colored output
    - ``KAXORRO_NO_COLOR``: Alternative to NO_COLOR
"""

import json
import sys
from typing import Any

from rich.console import Console
from rich.table import Table

from .exceptions import InvalidFieldError

# Global console state
_no_color = False
"""Whether color output is disabled."""

console = Console()
"""Main Rich console for stdout output."""

err_console = Console(stderr=True)
"""Rich console for stderr output (errors, warnings)."""


def set_no_color(value: bool) -> None:
    """Enable or disable colored output globally.

    When no-color mode is enabled, all Rich formatting is disabled
    and plain text is output instead.

    Args:
        value: True to disable colors, False to enable.

    Example:
        >>> set_no_color(True)  # Disable colors
        >>> print_success("Done")  # Prints without color
    """
    global _no_color, console, err_console
    _no_color = value
    console = Console(no_color=value, force_terminal=not value if value else None)
    err_console = Console(stderr=True, no_color=value, force_terminal=not value if value else None)


def get_console() -> Console:
    """Get the main console instance for stdout.

    Returns:
        The Rich Console configured for stdout.
    """
    return console


def get_err_console() -> Console:
    """Get the console instance for stderr.

    Returns:
        The Rich Console configured for stderr.
    """
    return err_console


def is_piped() -> bool:
    """Check if stdout is being piped to another command.

    Used to determine whether to output human-readable tables
    or machine-readable JSON.

    Returns:
        True if stdout is not a TTY (being piped), False if terminal.

    Example:
        >>> # In terminal: is_piped() returns False
        >>> # In pipeline (kaxorro ... | jq): is_piped() returns True
    """
    return not sys.stdout.isatty()


def format_value(value: Any) -> str:
    """Format a value for display in tables.

    Converts various types to human-readable strings:
    - None -> "-"
    - bool -> "yes" / "no"
    - int/float -> str(value) (including 0)
    - empty string -> "-"
    - empty dict -> "-"
    - list -> comma-separated values
    - other -> str(value)

    Args:
        value: The value to format.

    Returns:
        Formatted string representation.

    Example:
        >>> format_value(None)
        '-'
        >>> format_value(True)
        'yes'
        >>> format_value(0)
        '0'
        >>> format_value(["a", "b", "c"])
        'a, b, c'
    """
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, dict):
        if not value:
            return "-"
        return ", ".join(f"{k}={v}" for k, v in value.items())
    if isinstance(value, list):
        if not value:
            return "-"
        return ", ".join(str(v) for v in value)
    if value == "":
        return "-"
    return str(value)


def output_json(data: list[dict[str, Any]]) -> None:
    """Output data as pretty-printed JSON.

    Writes indented JSON to stdout. Non-JSON-serializable values
    are converted using str().

    Args:
        data: List of dictionaries to output.

    Example:
        >>> output_json([{"name": "test", "count": 5}])
        [
          {
            "name": "test",
            "count": 5
          }
        ]
    """
    print(json.dumps(data, indent=2, default=str))


def output_simple(data: list[dict[str, Any]], field: str) -> None:
    """Output a single field from each row, one per line.

    Useful for scripting where you need a simple list of values.

    Args:
        data: List of dictionaries.
        field: Field name to extract from each row.

    Example:
        >>> output_simple([{"name": "a"}, {"name": "b"}], "name")
        a
        b
    """
    for row in data:
        value = row.get(field, "")
        print(format_value(value))


def output_format(data: list[dict[str, Any]], fields: list[str]) -> None:
    """Output specified fields as a formatted table.

    If only one field is specified, uses simple output instead.
    Shows "No results found" message if data is empty.

    Args:
        data: List of dictionaries.
        fields: List of field names to display as columns.

    Example:
        >>> output_format([{"name": "test", "status": "active"}], ["name", "status"])
        # Prints a table with NAME and STATUS columns
    """
    if not data:
        err_console.print("[yellow]No results found[/yellow]")
        return

    if len(fields) == 1:
        output_simple(data, fields[0])
        return

    table = Table(show_header=True, header_style="bold cyan", box=None)

    for field in fields:
        table.add_column(field.upper(), overflow="ellipsis", no_wrap=True)

    for row in data:
        table.add_row(*[format_value(row.get(f)) for f in fields])

    console.print(table)


def output_verbose(data: list[dict[str, Any]], columns: list[str]) -> None:
    """Output all specified columns as a formatted table.

    Similar to output_format but intended for verbose/full output mode.
    Shows "No results found" message if data is empty.

    Args:
        data: List of dictionaries.
        columns: List of column names to display.
    """
    if not data:
        err_console.print("[yellow]No results found[/yellow]")
        return

    table = Table(show_header=True, header_style="bold cyan", box=None)

    for col in columns:
        table.add_column(col.upper(), overflow="ellipsis", no_wrap=True)

    for row in data:
        table.add_row(*[format_value(row.get(c)) for c in columns])

    console.print(table)


def validate_fields(fields: list[str], available: list[str]) -> None:
    """Validate that all requested fields exist in available columns.

    Args:
        fields: List of requested field names.
        available: List of valid field names.

    Raises:
        InvalidFieldError: If any field is not in available list.

    Example:
        >>> validate_fields(["name", "invalid"], ["name", "status"])
        InvalidFieldError: Invalid fields: invalid. Available: name, status
    """
    invalid = [f for f in fields if f not in available]
    if invalid:
        raise InvalidFieldError(invalid, available)


class OutputHandler:
    """Handles output based on format options and pipe detection.

    This class encapsulates the logic for choosing the appropriate
    output format based on CLI flags and terminal detection.

    Output modes (--output or aliases):
    - ``pretty``: Rich formatted tables with colors (default)
    - ``json``: JSON output
    - ``text``: Plain text for shell parsing (tab-delimited by default)
    - ``no-ansi``: Pretty tables without ANSI color codes

    Field selection (mutually exclusive):
    - ``--single/-1``: Single field output, one per line
    - ``--format``: Custom columns
    - ``--full``: All columns

    Attributes:
        format_fields: Comma-separated list of fields for --format.
        single: Whether --single/-1 flag is set.
        single_field: Field to use for single output.
        full: Whether --full flag is set.
        output_format: Output format (pretty, json, text, no-ansi).
        text_delimiter: Delimiter for text output mode.
        default_columns: Columns to show by default.
        all_columns: All available columns for validation.

    Example:
        >>> handler = OutputHandler(
        ...     default_columns=["name", "status"],
        ...     all_columns=["name", "status", "id", "created"]
        ... )
        >>> handler.output([{"name": "test", "status": "active"}])
    """

    def __init__(
        self,
        format_fields: str | None = None,
        single: bool = False,
        single_field: str = "name",
        full: bool = False,
        output_format: str = "pretty",
        text_delimiter: str = "\t",
        default_columns: list[str] | None = None,
        all_columns: list[str] | None = None,
    ):
        """Initialize output handler with configuration.

        Args:
            format_fields: Comma-separated field names for --format.
            single: Enable single-field-per-line output.
            single_field: Field to use for single output.
            full: Enable full output showing all columns.
            output_format: Output format (pretty, json, text, no-ansi).
            text_delimiter: Delimiter for text output mode.
            default_columns: Default columns to display.
            all_columns: All available columns for validation.
        """
        self.format_fields = format_fields
        self.single = single
        self.single_field = single_field
        self.full = full
        self.output_format = output_format
        self.text_delimiter = text_delimiter
        self.default_columns = default_columns or []
        self.all_columns = all_columns or []

    def output(self, data: list[dict[str, Any]]) -> None:
        """Output data based on configuration.

        Chooses the appropriate output method based on flags and
        whether stdout is a terminal or pipe.

        Args:
            data: List of dictionaries to output.
        """
        # --single / -1 takes priority
        if self.single:
            if self.output_format == "text":
                output_text_single(data, self.single_field, self.text_delimiter)
            else:
                output_simple(data, self.single_field)
            return

        # Determine columns to display
        if self.format_fields:
            columns = [f.strip() for f in self.format_fields.split(",")]
            validate_fields(columns, self.all_columns)
        elif self.full:
            columns = self.all_columns
        else:
            columns = self.default_columns

        # Output based on format
        if self.output_format == "json":
            output_json(data)
        elif self.output_format == "text":
            output_text(data, columns, self.text_delimiter)
        elif self.output_format == "no-ansi":
            # Use table output but with no-color mode (already set globally)
            if not data:
                print("No results found")
                return
            output_format(data, columns)
        else:  # pretty (default)
            if is_piped():
                output_json(data)
            else:
                output_format(data, columns)


def output_text(data: list[dict[str, Any]], columns: list[str], delimiter: str = "\t") -> None:
    """Output data as plain text with delimiter for shell parsing.

    Args:
        data: List of dictionaries.
        columns: List of column names to output.
        delimiter: Field delimiter (default: tab).

    Example:
        >>> output_text([{"name": "test", "status": "active"}], ["name", "status"])
        test\tactive
    """
    if not data:
        return
    for row in data:
        values = [str(row.get(c, "")) for c in columns]
        print(delimiter.join(values))


def output_text_single(data: list[dict[str, Any]], field: str, delimiter: str = "\t") -> None:
    """Output a single field from each row as plain text.

    Args:
        data: List of dictionaries.
        field: Field name to extract.
        delimiter: Not used for single field, but kept for consistency.

    Example:
        >>> output_text_single([{"name": "a"}, {"name": "b"}], "name")
        a
        b
    """
    for row in data:
        value = row.get(field, "")
        print(str(value) if value is not None else "")


def print_error(message: str) -> None:
    """Print an error message to stderr.

    Formats the message with a red "Error:" prefix.

    Args:
        message: The error message to display.

    Example:
        >>> print_error("File not found")
        Error: File not found
    """
    err_console.print(f"[red]Error:[/red] {message}")


def print_success(message: str) -> None:
    """Print a success message to stdout.

    Formats the message with a green checkmark prefix.

    Args:
        message: The success message to display.

    Example:
        >>> print_success("Client created")
        ✓ Client created
    """
    console.print(f"[green]✓[/green] {message}")


def print_warning(message: str) -> None:
    """Print a warning message to stderr.

    Formats the message with a yellow "Warning:" prefix.

    Args:
        message: The warning message to display.

    Example:
        >>> print_warning("This action cannot be undone")
        Warning: This action cannot be undone
    """
    err_console.print(f"[yellow]Warning:[/yellow] {message}")


def print_info(message: str) -> None:
    """Print an informational message to stdout.

    Formats the message with a blue arrow prefix.

    Args:
        message: The info message to display.

    Example:
        >>> print_info("Fetching data...")
        → Fetching data...
    """
    console.print(f"[blue]→[/blue] {message}")
