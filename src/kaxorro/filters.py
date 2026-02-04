"""Filtering and searching for query results.

This module provides filtering, searching, and sorting functionality
for query results returned by service queries. It supports a rich
expression syntax for field-based filtering.

Filter Expression Syntax:
    - ``field=value`` or ``field==value``: Exact match
    - ``field!=value``: Not equal
    - ``field>value``, ``field>=value``: Greater than (numeric or string)
    - ``field<value``, ``field<=value``: Less than (numeric or string)
    - ``field~pattern``: Regex match (case-insensitive)
    - ``field^prefix``: Starts with (case-insensitive)
    - ``field$suffix``: Ends with (case-insensitive)
    - ``field*substring``: Contains (case-insensitive)

Requires Python 3.14+.

Example:
    >>> from kaxorro.filters import FilterExpression, apply_filters, grep_filter
    >>> # Create and use a filter
    >>> f = FilterExpression("status=active")
    >>> f.matches({"status": "active", "name": "test"})
    True
    >>> # Apply multiple filters (AND logic)
    >>> data = [{"status": "active", "type": "A"}, {"status": "paused", "type": "A"}]
    >>> filters = [FilterExpression("status=active"), FilterExpression("type=A")]
    >>> apply_filters(data, filters)
    [{'status': 'active', 'type': 'A'}]
    >>> # Grep across all fields
    >>> grep_filter(data, "active")
    [{'status': 'active', 'type': 'A'}]
"""

import operator
import re
from collections.abc import Callable
from typing import Any


class FilterExpression:
    """Parse and evaluate filter expressions.

    A FilterExpression parses strings like ``status=active`` or ``name~pattern``
    and can test whether data rows match the expression.

    Attributes:
        expression: The original expression string.
        field: The field name being filtered.
        op: The operator string (=, !=, ~, etc.).
        value: The value to compare against.

    Example:
        >>> f = FilterExpression("name~^test")
        >>> f.field
        'name'
        >>> f.op
        '~'
        >>> f.matches({"name": "testing123"})
        True
    """

    OPERATORS: dict[str, Callable[[Any, Any], bool]] = {
        "==": operator.eq,
        "=": operator.eq,
        "!=": operator.ne,
        ">=": operator.ge,
        "<=": operator.le,
        ">": operator.gt,
        "<": operator.lt,
        "~": lambda a, b: bool(re.search(b, str(a), re.IGNORECASE)),  # regex match
        "^": lambda a, b: str(a).lower().startswith(str(b).lower()),  # starts with
        "$": lambda a, b: str(a).lower().endswith(str(b).lower()),  # ends with
        "*": lambda a, b: str(b).lower() in str(a).lower(),  # contains
    }
    """Mapping of operator strings to comparison functions.

    Each function takes (field_value, filter_value) and returns bool.
    """

    def __init__(self, expression: str):
        """Initialize a filter expression by parsing it.

        Args:
            expression: Filter string like "status=active" or "name~pattern".

        Raises:
            ValueError: If expression doesn't contain a valid operator.
        """
        self.expression = expression
        self.field, self.op, self.value = self._parse(expression)

    def _parse(self, expr: str) -> tuple:
        """Parse expression into (field, operator, value).

        Tries operators from longest to shortest to handle cases like
        ``>=`` before ``>``.

        Args:
            expr: The expression string to parse.

        Returns:
            Tuple of (field_name, operator, value).

        Raises:
            ValueError: If no valid operator found.
        """
        # Try operators from longest to shortest
        for op in sorted(self.OPERATORS.keys(), key=len, reverse=True):
            if op in expr:
                parts = expr.split(op, 1)
                if len(parts) == 2:
                    field = parts[0].strip()
                    value = parts[1].strip()
                    # Remove quotes if present
                    if value.startswith('"') and value.endswith('"'):
                        value = value[1:-1]
                    elif value.startswith("'") and value.endswith("'"):
                        value = value[1:-1]
                    return field, op, value

        raise ValueError(f"Invalid filter expression: {expr}. Use field=value, field~regex, etc.")

    def matches(self, row: dict[str, Any]) -> bool:
        """Check if a data row matches this filter.

        For comparison operators (>, <, >=, <=), attempts numeric
        comparison first, falling back to string comparison.

        Args:
            row: Dictionary representing a data row.

        Returns:
            True if the row matches the filter, False otherwise.
            Returns False if the field doesn't exist in the row.
        """
        value = row.get(self.field)

        if value is None:
            return False

        op_func = self.OPERATORS.get(self.op)
        if not op_func:
            return False

        try:
            # Try numeric comparison for >, <, >=, <=
            if self.op in (">", "<", ">=", "<="):
                try:
                    return op_func(float(value), float(self.value))
                except ValueError, TypeError:  # PEP 758: bracketless except
                    return op_func(str(value), str(self.value))

            return op_func(value, self.value)

        except TypeError, ValueError, re.error:  # PEP 758: bracketless except
            return False

    def __repr__(self) -> str:
        """Return string representation of the filter."""
        return f"FilterExpression({self.field} {self.op} {self.value})"


def parse_filters(filter_strs: list[str]) -> list[FilterExpression]:
    """Parse multiple filter expression strings.

    Args:
        filter_strs: List of filter strings to parse.

    Returns:
        List of FilterExpression objects.

    Raises:
        ValueError: If any expression is invalid.

    Example:
        >>> filters = parse_filters(["status=active", "type=A"])
        >>> len(filters)
        2
    """
    return [FilterExpression(f) for f in filter_strs]


def apply_filters(data: list[dict], filters: list[FilterExpression]) -> list[dict]:
    """Apply multiple filters to data with AND logic.

    A row must match ALL filters to be included in the result.

    Args:
        data: List of data rows (dictionaries).
        filters: List of FilterExpression objects.

    Returns:
        Filtered list containing only rows matching all filters.
        Returns original data if filters is empty.

    Example:
        >>> data = [{"a": 1, "b": 2}, {"a": 1, "b": 3}]
        >>> filters = [FilterExpression("a=1"), FilterExpression("b=2")]
        >>> apply_filters(data, filters)
        [{'a': 1, 'b': 2}]
    """
    if not filters:
        return data
    return [row for row in data if all(f.matches(row) for f in filters)]


def grep_filter(
    data: list[dict],
    pattern: str,
    fields: list[str] | None = None,
    case_sensitive: bool = False,
) -> list[dict]:
    """Filter rows where any field matches the pattern.

    Similar to grep, searches for pattern matches across multiple fields.
    The pattern is treated as a regex; invalid patterns are escaped and
    matched literally.

    Args:
        data: List of data rows (dictionaries).
        pattern: Search pattern (regex or literal string).
        fields: Specific fields to search in. If None, searches all fields.
        case_sensitive: If True, match case-sensitively (default: False).

    Returns:
        Rows where at least one searched field matches the pattern.

    Example:
        >>> data = [{"name": "Test", "status": "active"}, {"name": "Demo", "status": "paused"}]
        >>> grep_filter(data, "test")
        [{'name': 'Test', 'status': 'active'}]
        >>> grep_filter(data, "active", fields=["status"])
        [{'name': 'Test', 'status': 'active'}]
    """
    flags = 0 if case_sensitive else re.IGNORECASE

    try:
        regex = re.compile(pattern, flags)
    except re.error:
        # Escape pattern if it's not valid regex
        regex = re.compile(re.escape(pattern), flags)

    def matches_row(row: dict) -> bool:
        search_fields = fields or list(row.keys())
        return any(
            regex.search(str(row.get(f, "")))
            for f in search_fields
            if row.get(f) is not None
        )

    return [row for row in data if matches_row(row)]


def sort_data(
    data: list[dict],
    sort_by: str,
    reverse: bool = False,
) -> list[dict]:
    """Sort data by a specific field.

    Attempts numeric sorting first; falls back to case-insensitive
    string sorting. Rows with None values are sorted to the end
    (or beginning if reversed).

    Args:
        data: List of data rows (dictionaries).
        sort_by: Field name to sort by.
        reverse: If True, sort in descending order (default: False).

    Returns:
        New sorted list (original list is not modified).

    Example:
        >>> data = [{"name": "B", "count": 2}, {"name": "A", "count": 10}]
        >>> sort_data(data, "name")
        [{'name': 'A', 'count': 10}, {'name': 'B', 'count': 2}]
        >>> sort_data(data, "count", reverse=True)
        [{'name': 'A', 'count': 10}, {'name': 'B', 'count': 2}]
    """
    def sort_key(row: dict) -> Any:
        value = row.get(sort_by)
        if value is None:
            return "" if not reverse else "\xff" * 100
        # Try numeric sort
        try:
            return float(value)
        except ValueError, TypeError:  # PEP 758: bracketless except
            return str(value).lower()

    return sorted(data, key=sort_key, reverse=reverse)
