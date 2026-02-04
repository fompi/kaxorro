"""Tests for output formatting module."""

import json
import pytest
from io import StringIO
from unittest.mock import patch

from kaxorro.output import (
    OutputHandler,
    format_value,
    is_piped,
    output_json,
    output_simple,
    output_format,
    output_verbose,
    set_no_color,
    validate_fields,
    get_console,
    get_err_console,
    print_error,
    print_success,
    print_warning,
    print_info,
)
from kaxorro.exceptions import InvalidFieldError


class TestFormatValue:
    """Tests for format_value function."""

    def test_format_none(self):
        assert format_value(None) == "-"

    def test_format_bool_true(self):
        assert format_value(True) == "yes"

    def test_format_bool_false(self):
        assert format_value(False) == "no"

    def test_format_list(self):
        assert format_value(["a", "b", "c"]) == "a, b, c"

    def test_format_empty_list(self):
        assert format_value([]) == "-"

    def test_format_empty_dict(self):
        assert format_value({}) == "-"

    def test_format_dict_with_values(self):
        assert format_value({"env": "prod", "tier": "web"}) == "env=prod, tier=web"

    def test_format_zero(self):
        """Zero should display as '0', not '-'."""
        assert format_value(0) == "0"

    def test_format_empty_string(self):
        assert format_value("") == "-"

    def test_format_string(self):
        assert format_value("test") == "test"

    def test_format_number(self):
        assert format_value(42) == "42"

    def test_format_float(self):
        assert format_value(3.14) == "3.14"


class TestValidateFields:
    """Tests for field validation."""

    def test_valid_fields(self):
        validate_fields(["name", "ip"], ["name", "ip", "status"])

    def test_invalid_fields(self):
        with pytest.raises(InvalidFieldError) as exc_info:
            validate_fields(["name", "invalid"], ["name", "ip", "status"])
        assert "invalid" in exc_info.value.invalid_fields

    def test_multiple_invalid_fields(self):
        with pytest.raises(InvalidFieldError) as exc_info:
            validate_fields(["bad1", "bad2"], ["name", "ip"])
        assert set(exc_info.value.invalid_fields) == {"bad1", "bad2"}


class TestOutputJson:
    """Tests for JSON output."""

    def test_output_json(self):
        data = [{"name": "test", "value": 123}]
        with patch("sys.stdout", new=StringIO()) as fake_out:
            output_json(data)
            output = fake_out.getvalue()
            parsed = json.loads(output)
            assert parsed == data

    def test_output_json_empty(self):
        with patch("sys.stdout", new=StringIO()) as fake_out:
            output_json([])
            output = fake_out.getvalue()
            assert json.loads(output) == []


class TestOutputSimple:
    """Tests for simple output mode."""

    def test_output_simple(self):
        data = [
            {"name": "server1", "ip": "1.1.1.1"},
            {"name": "server2", "ip": "2.2.2.2"},
        ]
        with patch("sys.stdout", new=StringIO()) as fake_out:
            output_simple(data, "name")
            output = fake_out.getvalue()
            assert "server1" in output
            assert "server2" in output

    def test_output_simple_ip_field(self):
        data = [{"name": "server1", "ip": "1.1.1.1"}]
        with patch("sys.stdout", new=StringIO()) as fake_out:
            output_simple(data, "ip")
            assert "1.1.1.1" in fake_out.getvalue()

    def test_output_simple_missing_field(self):
        data = [{"name": "server1"}]
        with patch("sys.stdout", new=StringIO()) as fake_out:
            output_simple(data, "missing")
            # Should output "-" for missing field
            output = fake_out.getvalue().strip()
            assert output == "-"


class TestOutputHandler:
    """Tests for OutputHandler class."""

    def test_single_mode(self):
        handler = OutputHandler(single=True, single_field="name")
        data = [{"name": "test", "ip": "1.1.1.1"}]
        with patch("sys.stdout", new=StringIO()) as fake_out:
            handler.output(data)
            assert "test" in fake_out.getvalue()

    def test_json_mode(self):
        handler = OutputHandler(output_format="json")
        data = [{"name": "test"}]
        with patch("sys.stdout", new=StringIO()) as fake_out:
            handler.output(data)
            parsed = json.loads(fake_out.getvalue())
            assert parsed == data

    def test_format_fields_single(self):
        handler = OutputHandler(
            format_fields="name",
            all_columns=["name", "ip", "status"],
        )
        data = [{"name": "test", "ip": "1.1.1.1"}]
        # Mock is_piped to return False
        with patch("kaxorro.output.is_piped", return_value=False):
            with patch("sys.stdout", new=StringIO()) as fake_out:
                handler.output(data)
                assert "test" in fake_out.getvalue()

    def test_format_fields_invalid(self):
        handler = OutputHandler(
            format_fields="invalid_field",
            all_columns=["name", "ip"],
        )
        with pytest.raises(InvalidFieldError):
            handler.output([{"name": "test"}])


class TestNoColorMode:
    """Tests for no-color mode."""

    def test_set_no_color(self):
        # Should not raise
        set_no_color(True)
        set_no_color(False)


class TestIsPiped:
    """Tests for pipe detection."""

    def test_is_piped_tty(self):
        with patch("sys.stdout.isatty", return_value=True):
            assert is_piped() is False

    def test_is_piped_not_tty(self):
        with patch("sys.stdout.isatty", return_value=False):
            assert is_piped() is True


class TestConsoleGetters:
    """Tests for console getter functions."""

    def test_get_console(self):
        console = get_console()
        assert console is not None

    def test_get_err_console(self):
        err_console = get_err_console()
        assert err_console is not None


class TestPrintFunctions:
    """Tests for print helper functions."""

    def test_print_error(self, capsys):
        print_error("Test error message")
        captured = capsys.readouterr()
        assert "error" in captured.err.lower() or "Test error message" in captured.err

    def test_print_success(self, capsys):
        print_success("Operation completed")
        captured = capsys.readouterr()
        assert "Operation completed" in captured.out

    def test_print_warning(self, capsys):
        print_warning("Be careful")
        captured = capsys.readouterr()
        assert "Be careful" in captured.err or "warning" in captured.err.lower()

    def test_print_info(self, capsys):
        print_info("Some information")
        captured = capsys.readouterr()
        assert "Some information" in captured.out


class TestOutputFormat:
    """Tests for output_format function."""

    def test_output_format_empty(self, capsys):
        output_format([], ["name", "status"])
        captured = capsys.readouterr()
        assert "no results" in captured.err.lower()

    def test_output_format_single_field(self):
        """Single field uses simple output."""
        data = [{"name": "test1"}, {"name": "test2"}]
        with patch("sys.stdout", new=StringIO()) as fake_out:
            output_format(data, ["name"])
            output = fake_out.getvalue()
            assert "test1" in output
            assert "test2" in output


class TestOutputVerbose:
    """Tests for output_verbose function."""

    def test_output_verbose_empty(self, capsys):
        output_verbose([], ["name", "status"])
        captured = capsys.readouterr()
        assert "no results" in captured.err.lower()

    def test_output_verbose_with_data(self, capsys):
        """Test verbose output with actual data."""
        data = [
            {"name": "server1", "status": "running", "ip": "1.2.3.4"},
            {"name": "server2", "status": "stopped", "ip": "5.6.7.8"},
        ]
        output_verbose(data, ["name", "status", "ip"])
        captured = capsys.readouterr()
        # Should contain the table output
        assert "server1" in captured.out or "SERVER1" in captured.out.upper()


class TestOutputFormat:
    """Tests for output_format function - additional."""

    def test_output_format_multiple_fields(self, capsys):
        """Test output_format with multiple fields creates a table."""
        data = [
            {"name": "example.com", "status": "active"},
            {"name": "test.com", "status": "paused"},
        ]
        output_format(data, ["name", "status"])
        captured = capsys.readouterr()
        # Should have table output
        assert "example.com" in captured.out or "EXAMPLE.COM" in captured.out.upper()


class TestOutputHandlerFullMode:
    """Tests for OutputHandler with full mode."""

    def test_full_mode_piped(self):
        """Full mode outputs JSON when piped."""
        handler = OutputHandler(
            full=True,
            all_columns=["name", "ip", "status"],
        )
        data = [{"name": "test", "ip": "1.1.1.1", "status": "active"}]
        with patch("kaxorro.output.is_piped", return_value=True):
            with patch("sys.stdout", new=StringIO()) as fake_out:
                handler.output(data)
                parsed = json.loads(fake_out.getvalue())
                assert parsed == data

    def test_format_fields_piped(self):
        """Format fields outputs JSON when piped."""
        handler = OutputHandler(
            format_fields="name,ip",
            all_columns=["name", "ip", "status"],
        )
        data = [{"name": "test", "ip": "1.1.1.1"}]
        with patch("kaxorro.output.is_piped", return_value=True):
            with patch("sys.stdout", new=StringIO()) as fake_out:
                handler.output(data)
                parsed = json.loads(fake_out.getvalue())
                assert parsed == data

    def test_default_columns_piped(self):
        """Default columns output JSON when piped."""
        handler = OutputHandler(
            default_columns=["name", "status"],
            all_columns=["name", "ip", "status"],
        )
        data = [{"name": "test", "status": "active"}]
        with patch("kaxorro.output.is_piped", return_value=True):
            with patch("sys.stdout", new=StringIO()) as fake_out:
                handler.output(data)
                parsed = json.loads(fake_out.getvalue())
                assert parsed == data
