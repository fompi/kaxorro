"""Tests for filters module."""

import pytest
from kaxorro.filters import (
    FilterExpression,
    apply_filters,
    grep_filter,
    parse_filters,
    sort_data,
)


class TestFilterExpression:
    """Tests for FilterExpression class."""

    def test_parse_equals(self):
        """Test parsing equals expression."""
        f = FilterExpression("status=active")
        assert f.field == "status"
        assert f.op == "="
        assert f.value == "active"

    def test_parse_not_equals(self):
        """Test parsing not equals expression."""
        f = FilterExpression("status!=inactive")
        assert f.field == "status"
        assert f.op == "!="
        assert f.value == "inactive"

    def test_parse_regex(self):
        """Test parsing regex expression."""
        f = FilterExpression("name~web-.*")
        assert f.field == "name"
        assert f.op == "~"
        assert f.value == "web-.*"

    def test_parse_greater_than(self):
        """Test parsing greater than expression."""
        f = FilterExpression("ttl>300")
        assert f.field == "ttl"
        assert f.op == ">"
        assert f.value == "300"

    def test_parse_quoted_value(self):
        """Test parsing expression with quoted value."""
        f = FilterExpression('name="my server"')
        assert f.value == "my server"

    def test_matches_equals(self):
        """Test matching equals."""
        f = FilterExpression("status=active")
        assert f.matches({"status": "active"}) is True
        assert f.matches({"status": "inactive"}) is False

    def test_matches_not_equals(self):
        """Test matching not equals."""
        f = FilterExpression("status!=inactive")
        assert f.matches({"status": "active"}) is True
        assert f.matches({"status": "inactive"}) is False

    def test_matches_regex(self):
        """Test matching regex."""
        f = FilterExpression("name~web-\\d+")
        assert f.matches({"name": "web-01"}) is True
        assert f.matches({"name": "web-99"}) is True
        assert f.matches({"name": "db-01"}) is False

    def test_matches_greater_than(self):
        """Test matching greater than."""
        f = FilterExpression("ttl>300")
        assert f.matches({"ttl": 600}) is True
        assert f.matches({"ttl": 300}) is False
        assert f.matches({"ttl": 100}) is False

    def test_matches_contains(self):
        """Test matching contains."""
        f = FilterExpression("name*server")
        assert f.matches({"name": "web-server-01"}) is True
        assert f.matches({"name": "database"}) is False

    def test_matches_starts_with(self):
        """Test matching starts with."""
        f = FilterExpression("name^web")
        assert f.matches({"name": "web-server"}) is True
        assert f.matches({"name": "db-server"}) is False

    def test_matches_ends_with(self):
        """Test matching ends with."""
        f = FilterExpression("name$-01")
        assert f.matches({"name": "web-01"}) is True
        assert f.matches({"name": "web-02"}) is False

    def test_matches_missing_field(self):
        """Test matching with missing field returns False."""
        f = FilterExpression("status=active")
        assert f.matches({"name": "test"}) is False

    def test_invalid_expression(self):
        """Test invalid expression raises error."""
        with pytest.raises(ValueError):
            FilterExpression("invalid")


class TestApplyFilters:
    """Tests for apply_filters function."""

    def test_apply_single_filter(self):
        """Test applying a single filter."""
        data = [
            {"name": "web-1", "status": "active"},
            {"name": "web-2", "status": "inactive"},
            {"name": "db-1", "status": "active"},
        ]
        filters = parse_filters(["status=active"])
        result = apply_filters(data, filters)

        assert len(result) == 2
        assert all(r["status"] == "active" for r in result)

    def test_apply_multiple_filters_and(self):
        """Test applying multiple filters (AND)."""
        data = [
            {"name": "web-1", "status": "active", "type": "vm"},
            {"name": "web-2", "status": "inactive", "type": "vm"},
            {"name": "db-1", "status": "active", "type": "physical"},
        ]
        filters = parse_filters(["status=active", "type=vm"])
        result = apply_filters(data, filters)

        assert len(result) == 1
        assert result[0]["name"] == "web-1"

    def test_apply_empty_filters(self):
        """Test applying empty filter list returns all data."""
        data = [{"name": "a"}, {"name": "b"}]
        result = apply_filters(data, [])

        assert result == data


class TestGrepFilter:
    """Tests for grep_filter function."""

    def test_grep_simple(self):
        """Test simple grep search."""
        data = [
            {"name": "web-server", "ip": "1.2.3.4"},
            {"name": "database", "ip": "5.6.7.8"},
        ]
        result = grep_filter(data, "web")

        assert len(result) == 1
        assert result[0]["name"] == "web-server"

    def test_grep_any_field(self):
        """Test grep searches all fields."""
        data = [
            {"name": "server-1", "ip": "192.168.1.1"},
            {"name": "server-2", "ip": "10.0.0.1"},
        ]
        result = grep_filter(data, "192")

        assert len(result) == 1
        assert result[0]["name"] == "server-1"

    def test_grep_case_insensitive(self):
        """Test grep is case insensitive by default."""
        data = [{"name": "WebServer"}, {"name": "database"}]
        result = grep_filter(data, "webserver")

        assert len(result) == 1

    def test_grep_specific_fields(self):
        """Test grep with specific fields."""
        data = [
            {"name": "web", "description": "database server"},
            {"name": "db", "description": "web server"},
        ]
        result = grep_filter(data, "web", fields=["name"])

        assert len(result) == 1
        assert result[0]["name"] == "web"

    def test_grep_regex(self):
        """Test grep with regex pattern."""
        data = [
            {"name": "web-01"},
            {"name": "web-02"},
            {"name": "db-01"},
        ]
        result = grep_filter(data, "web-\\d+")

        assert len(result) == 2


class TestSortData:
    """Tests for sort_data function."""

    def test_sort_string(self):
        """Test sorting by string field."""
        data = [
            {"name": "charlie"},
            {"name": "alpha"},
            {"name": "bravo"},
        ]
        result = sort_data(data, "name")

        assert result[0]["name"] == "alpha"
        assert result[1]["name"] == "bravo"
        assert result[2]["name"] == "charlie"

    def test_sort_numeric(self):
        """Test sorting by numeric field."""
        data = [
            {"ttl": 300},
            {"ttl": 60},
            {"ttl": 3600},
        ]
        result = sort_data(data, "ttl")

        assert result[0]["ttl"] == 60
        assert result[1]["ttl"] == 300
        assert result[2]["ttl"] == 3600

    def test_sort_reverse(self):
        """Test sorting in reverse order."""
        data = [
            {"name": "a"},
            {"name": "c"},
            {"name": "b"},
        ]
        result = sort_data(data, "name", reverse=True)

        assert result[0]["name"] == "c"
        assert result[2]["name"] == "a"
