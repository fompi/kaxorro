"""Output formatting for kaxorro."""

import json
import sys
from typing import Any, Dict, List, Optional

from rich.console import Console
from rich.table import Table

from .exceptions import InvalidFieldError

# Global console state
_no_color = False
console = Console()
err_console = Console(stderr=True)


def set_no_color(value: bool) -> None:
    """Set no-color mode for all output."""
    global _no_color, console, err_console
    _no_color = value
    console = Console(no_color=value, force_terminal=not value if value else None)
    err_console = Console(stderr=True, no_color=value, force_terminal=not value if value else None)


def get_console() -> Console:
    """Get the current console instance."""
    return console


def get_err_console() -> Console:
    """Get the current stderr console instance."""
    return err_console


def is_piped() -> bool:
    """Check if stdout is being piped."""
    return not sys.stdout.isatty()


def format_value(value: Any) -> str:
    """Format a value for display."""
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    return str(value)


def output_json(data: List[Dict[str, Any]]) -> None:
    """Output data as JSON."""
    print(json.dumps(data, indent=2, default=str))


def output_simple(data: List[Dict[str, Any]], field: str) -> None:
    """Output single field, one per line."""
    for row in data:
        value = row.get(field, "")
        print(format_value(value))


def output_format(data: List[Dict[str, Any]], fields: List[str]) -> None:
    """Output specified fields as a table."""
    if not data:
        err_console.print("[yellow]No results found[/yellow]")
        return

    if len(fields) == 1:
        output_simple(data, fields[0])
        return

    table = Table(show_header=True, header_style="bold cyan")

    for field in fields:
        table.add_column(field.upper())

    for row in data:
        table.add_row(*[format_value(row.get(f)) for f in fields])

    console.print(table)


def output_verbose(data: List[Dict[str, Any]], columns: List[str]) -> None:
    """Output all specified columns as a formatted table."""
    if not data:
        err_console.print("[yellow]No results found[/yellow]")
        return

    table = Table(show_header=True, header_style="bold cyan")

    for col in columns:
        table.add_column(col.upper())

    for row in data:
        table.add_row(*[format_value(row.get(c)) for c in columns])

    console.print(table)


def validate_fields(fields: List[str], available: List[str]) -> None:
    """Validate that all requested fields exist."""
    invalid = [f for f in fields if f not in available]
    if invalid:
        raise InvalidFieldError(invalid, available)


class OutputHandler:
    """Handles output based on format options and pipe detection."""

    def __init__(
        self,
        format_fields: Optional[str] = None,
        simple: bool = False,
        full: bool = False,
        force_json: bool = False,
        default_simple_field: str = "name",
        default_columns: Optional[List[str]] = None,
        all_columns: Optional[List[str]] = None,
    ):
        self.format_fields = format_fields
        self.simple = simple
        self.full = full
        self.force_json = force_json
        self.default_simple_field = default_simple_field
        self.default_columns = default_columns or []
        self.all_columns = all_columns or []

    def output(self, data: List[Dict[str, Any]]) -> None:
        """Output data based on configuration."""
        # --simple / -s takes priority and NEVER outputs JSON
        if self.simple:
            output_simple(data, self.default_simple_field)
            return

        # JSON if forced with --json
        if self.force_json:
            output_json(data)
            return

        # --format specified
        if self.format_fields:
            fields = [f.strip() for f in self.format_fields.split(",")]
            validate_fields(fields, self.all_columns)
            if is_piped():
                output_json(data)
            else:
                output_format(data, fields)
            return

        # --full: show all columns
        if self.full:
            if is_piped():
                output_json(data)
            else:
                output_verbose(data, self.all_columns)
            return

        # Default: show default columns (or JSON if piped)
        if is_piped():
            output_json(data)
        else:
            output_verbose(data, self.default_columns)


def print_error(message: str) -> None:
    """Print error message to stderr."""
    err_console.print(f"[red]Error:[/red] {message}")


def print_success(message: str) -> None:
    """Print success message."""
    console.print(f"[green]✓[/green] {message}")


def print_warning(message: str) -> None:
    """Print warning message to stderr."""
    err_console.print(f"[yellow]Warning:[/yellow] {message}")


def print_info(message: str) -> None:
    """Print info message."""
    console.print(f"[blue]→[/blue] {message}")
