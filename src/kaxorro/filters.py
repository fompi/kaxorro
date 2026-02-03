"""Filtering and searching for query results."""

import operator
import re
from typing import Any, Callable, Dict, List, Optional


class FilterExpression:
    """Parse and evaluate filter expressions like 'status=active' or 'name~pattern'."""

    OPERATORS: Dict[str, Callable[[Any, Any], bool]] = {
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

    def __init__(self, expression: str):
        self.expression = expression
        self.field, self.op, self.value = self._parse(expression)

    def _parse(self, expr: str) -> tuple:
        """Parse expression into (field, operator, value)."""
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

    def matches(self, row: Dict[str, Any]) -> bool:
        """Check if row matches this filter."""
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
                except (ValueError, TypeError):
                    return op_func(str(value), str(self.value))

            return op_func(value, self.value)

        except (TypeError, ValueError, re.error):
            return False

    def __repr__(self) -> str:
        return f"FilterExpression({self.field} {self.op} {self.value})"


def parse_filters(filter_strs: List[str]) -> List[FilterExpression]:
    """Parse multiple filter expressions."""
    return [FilterExpression(f) for f in filter_strs]


def apply_filters(data: List[Dict], filters: List[FilterExpression]) -> List[Dict]:
    """Apply filters to data (AND between all filters)."""
    if not filters:
        return data
    return [row for row in data if all(f.matches(row) for f in filters)]


def grep_filter(
    data: List[Dict],
    pattern: str,
    fields: Optional[List[str]] = None,
    case_sensitive: bool = False,
) -> List[Dict]:
    """Filter rows where any field contains the pattern."""
    flags = 0 if case_sensitive else re.IGNORECASE

    try:
        regex = re.compile(pattern, flags)
    except re.error:
        # Escape pattern if it's not valid regex
        regex = re.compile(re.escape(pattern), flags)

    def matches_row(row: Dict) -> bool:
        search_fields = fields or list(row.keys())
        return any(
            regex.search(str(row.get(f, "")))
            for f in search_fields
            if row.get(f) is not None
        )

    return [row for row in data if matches_row(row)]


def sort_data(
    data: List[Dict],
    sort_by: str,
    reverse: bool = False,
) -> List[Dict]:
    """Sort data by field."""
    def sort_key(row: Dict) -> Any:
        value = row.get(sort_by)
        if value is None:
            return "" if not reverse else "\xff" * 100
        # Try numeric sort
        try:
            return float(value)
        except (ValueError, TypeError):
            return str(value).lower()

    return sorted(data, key=sort_key, reverse=reverse)
