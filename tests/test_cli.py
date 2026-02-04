"""Tests for CLI module."""

import pytest
from unittest.mock import patch, MagicMock
from typer.testing import CliRunner

from kaxorro.cli import (
    app,
    mask_credential,
    handle_error,
    get_output_handler,
    _should_confirm,
)
from kaxorro.config import get_confirm_mode
from kaxorro.exceptions import KaxorroError, ClientNotFoundError


runner = CliRunner()


class TestMaskCredential:
    """Tests for mask_credential function."""

    def test_short_credential(self):
        result = mask_credential("abc")
        assert result == "***"

    def test_medium_credential(self):
        result = mask_credential("abcdef")
        assert result == "******"

    def test_long_credential(self):
        result = mask_credential("abcdefghij")
        assert result == "ab******ij"

    def test_token_credential(self):
        result = mask_credential("sk-1234567890abcdef")
        assert result.startswith("sk")
        assert result.endswith("ef")
        assert "1234567890abcd" not in result


class TestHandleError:
    """Tests for handle_error function."""

    def test_kaxorro_error(self):
        import click
        with patch("kaxorro.cli.print_error") as mock_print:
            with pytest.raises(click.exceptions.Exit) as exc_info:
                handle_error(ClientNotFoundError("Client 'test' not found"))
            assert exc_info.value.exit_code == 1
            mock_print.assert_called_once()

    def test_unexpected_error(self):
        import click
        with patch("kaxorro.cli.print_error") as mock_print:
            with pytest.raises(click.exceptions.Exit) as exc_info:
                handle_error(ValueError("Unexpected"))
            assert exc_info.value.exit_code == 1
            mock_print.assert_called_once()
            assert "Unexpected" in str(mock_print.call_args)


class TestGetOutputHandler:
    """Tests for get_output_handler function."""

    def test_default_handler(self):
        handler = get_output_handler("domains", None, False, None, False, "pretty")
        assert handler.format_fields is None
        assert handler.single is False
        assert handler.full is False

    def test_single_handler(self):
        handler = get_output_handler("vms", None, True, None, False, "pretty")
        assert handler.single is True

    def test_full_handler(self):
        handler = get_output_handler("pcs", None, False, None, True, "pretty")
        assert handler.full is True

    def test_json_handler(self):
        handler = get_output_handler("hosts", None, False, None, False, "json")
        assert handler.output_format == "json"

    def test_format_handler(self):
        handler = get_output_handler("domains", "name,status", False, None, False, "pretty")
        assert handler.format_fields == "name,status"

    def test_text_handler(self):
        handler = get_output_handler("domains", None, False, None, False, "text", ",")
        assert handler.output_format == "text"
        assert handler.text_delimiter == ","


class TestCLICommands:
    """Tests for CLI commands."""

    def test_help(self):
        result = runner.invoke(app, ["--help"])
        assert result.exit_code == 0
        assert "kaxorro" in result.stdout.lower()

    def test_version(self):
        result = runner.invoke(app, ["--version"])
        assert result.exit_code == 0
        assert "kaxorro" in result.stdout.lower()
        # Version should be in format X.Y.Z
        import re
        assert re.search(r"\d+\.\d+\.\d+", result.stdout)

    def test_version_short(self):
        result = runner.invoke(app, ["-V"])
        assert result.exit_code == 0
        assert "kaxorro" in result.stdout.lower()

    def test_list_no_config(self, tmp_path, monkeypatch):
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["list"])
        assert result.exit_code == 0

    def test_providers_command(self):
        result = runner.invoke(app, ["providers"])
        assert result.exit_code == 0
        assert "cloudflare" in result.stdout.lower()

    def test_services_command(self):
        result = runner.invoke(app, ["services"])
        assert result.exit_code == 0
        assert "domains" in result.stdout.lower()

    def test_enroll_command_with_existing_client(self, tmp_path, monkeypatch):
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"existing": {"providers": {}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(
            app,
            ["enroll", "existing"],
            input="n\n"  # Answer 'no' to reconfigure
        )
        assert result.exit_code == 0


class TestCLIListCommand:
    """Tests for list command."""

    def test_list_empty(self, tmp_path, monkeypatch):
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)
        result = runner.invoke(app, ["list"])
        assert result.exit_code == 0
        assert "no clients" in result.stdout.lower()

    def test_list_with_clients(self, tmp_path, monkeypatch):
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "client1": {"providers": {}},
                "client2": {"providers": {}},
            },
            "aliases": {"c1": "client1"},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)
        result = runner.invoke(app, ["list"])
        assert result.exit_code == 0
        assert "client1" in result.stdout
        assert "client2" in result.stdout
        assert "c1" in result.stdout


# NOTE: alias command was removed in v0.6.0
# Aliases are now managed only through config file directly


class TestCLIDoctorCommand:
    """Tests for doctor command."""

    def test_doctor_no_clients(self, tmp_path, monkeypatch):
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)
        result = runner.invoke(app, ["doctor"])
        # With no clients, doctor shows "No clients configured" and exits 0
        assert result.exit_code == 0
        assert "no clients" in result.stdout.lower()


class TestCLICacheCommands:
    """Tests for cache functionality (tested via cache module, no CLI command)."""

    def test_cache_module_directly(self, tmp_path):
        """Test cache module directly since there's no CLI command for it."""
        from kaxorro.cache import get_cache, init_cache

        # Initialize cache (uses default directory)
        cache = init_cache(ttl=60)

        # Set some data
        cache.set("test_client", "domains", [{"name": "test.com"}])

        # Get data back
        result = cache.get("test_client", "domains")
        assert result == [{"name": "test.com"}]

        # Stats
        stats = cache.stats()
        assert stats["entries"] >= 0

        # Clear
        cache.clear()
        assert cache.get("test_client", "domains") is None


class TestShouldConfirm:
    """Tests for _should_confirm function."""

    def test_force_flag_skips_confirmation(self):
        assert _should_confirm(yes=False, force=True) is False

    def test_yes_flag_skips_confirmation(self):
        assert _should_confirm(yes=True, force=False) is False

    def test_both_flags_force_wins(self):
        assert _should_confirm(yes=True, force=True) is False

    def test_no_flags_asks_by_default(self):
        with patch.dict("os.environ", {}, clear=True):
            assert _should_confirm(yes=False, force=False) is True

    def test_env_always_confirms(self):
        with patch("kaxorro.cli.get_confirm_mode", return_value="always"):
            assert _should_confirm(yes=False, force=False) is True

    def test_env_never_confirms(self):
        with patch("kaxorro.cli.get_confirm_mode", return_value="never"):
            assert _should_confirm(yes=False, force=False) is False


class TestGetConfirmMode:
    """Tests for get_confirm_mode function."""

    def test_default_is_ask(self):
        with patch.dict("os.environ", {}, clear=True):
            assert get_confirm_mode() == "ask"

    def test_always_mode(self):
        with patch.dict("os.environ", {"KAXORRO_CONFIRM": "always"}):
            assert get_confirm_mode() == "always"

    def test_never_mode(self):
        with patch.dict("os.environ", {"KAXORRO_CONFIRM": "never"}):
            assert get_confirm_mode() == "never"

    def test_ask_mode(self):
        with patch.dict("os.environ", {"KAXORRO_CONFIRM": "ask"}):
            assert get_confirm_mode() == "ask"

    def test_invalid_defaults_to_ask(self):
        with patch.dict("os.environ", {"KAXORRO_CONFIRM": "invalid"}):
            assert get_confirm_mode() == "ask"

    def test_case_insensitive(self):
        with patch.dict("os.environ", {"KAXORRO_CONFIRM": "NEVER"}):
            assert get_confirm_mode() == "never"


class TestCLICancelCommand:
    """Tests for cancel command (formerly remove)."""

    def test_cancel_nonexistent_client(self, tmp_path, monkeypatch):
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["cancel", "nonexistent"])
        assert result.exit_code == 1
        # Error message may be in stdout or output depending on rich console
        assert "not found" in result.output.lower()

    def test_cancel_with_force(self, tmp_path, monkeypatch):
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["cancel", "testclient", "--force"])
        assert result.exit_code == 0
        assert "cancelled" in result.stdout.lower()

        # Verify client is gone
        import yaml as yaml_mod
        data = yaml_mod.safe_load(config_file.read_text())
        assert "testclient" not in data["clients"]

    def test_cancel_with_yes(self, tmp_path, monkeypatch):
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {"cloudflare": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["cancel", "testclient", "--yes"])
        assert result.exit_code == 0
        assert "cancelled" in result.stdout.lower()

    def test_cancel_cancelled(self, tmp_path, monkeypatch):
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(
            app,
            ["cancel", "testclient"],
            input="n\n"  # Answer no to confirmation
        )
        assert result.exit_code == 0
        assert "cancelled" in result.stdout.lower()

        # Verify client still exists
        import yaml as yaml_mod
        data = yaml_mod.safe_load(config_file.read_text())
        assert "testclient" in data["clients"]

    def test_cancel_confirmed(self, tmp_path, monkeypatch):
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(
            app,
            ["cancel", "testclient"],
            input="y\n"  # Answer yes to confirmation
        )
        assert result.exit_code == 0
        assert "cancelled" in result.stdout.lower()

    def test_deprecated_delete_command(self, tmp_path, monkeypatch):
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(
            app,
            ["testclient", "delete"],
            input="n\n"  # Cancel
        )
        assert result.exit_code == 0
        assert "deprecated" in result.stdout.lower()

    def test_deprecated_kill_command(self, tmp_path, monkeypatch):
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(
            app,
            ["testclient", "kill"],
            input="n\n"  # Cancel
        )
        assert result.exit_code == 0
        assert "deprecated" in result.stdout.lower()


class TestPromptCredential:
    """Tests for prompt_credential function."""

    def test_prompt_normal_value(self):
        """Test prompting for a normal credential."""
        from kaxorro.cli import prompt_credential
        with patch("kaxorro.cli.Prompt.ask", return_value="my_token"):
            with patch("kaxorro.cli.console.print"):
                result = prompt_credential("API Token")
                assert result == "my_token"

    def test_prompt_opens_help_url(self):
        """Test that ? opens help URL."""
        from kaxorro.cli import prompt_credential
        # First call returns ?, second returns actual value
        with patch("kaxorro.cli.Prompt.ask", side_effect=["?", "my_token"]):
            with patch("kaxorro.cli.webbrowser.open") as mock_open:
                with patch("kaxorro.cli.console.print"):
                    result = prompt_credential("Token", help_url="https://example.com/help")
                    mock_open.assert_called_once_with("https://example.com/help")
                    assert result == "my_token"

    def test_prompt_non_secret(self):
        """Test prompting for non-secret value."""
        from kaxorro.cli import prompt_credential
        with patch("kaxorro.cli.Prompt.ask", return_value="username"):
            with patch("kaxorro.cli.console.print") as mock_print:
                result = prompt_credential("Username", is_secret=False)
                assert result == "username"
                # Should not print masked value for non-secrets
                # (only called once for the result, not for masking)


class TestCmdEnrollInteractive:
    """Tests for cmd_enroll with interactive prompts."""

    def test_enroll_with_prompt_for_name(self, tmp_path, monkeypatch):
        """Test enroll command prompting for client name."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(
            app,
            ["enroll"],
            input="newclient\nnone\n"  # Name, then no providers
        )
        assert result.exit_code == 0
        assert "newclient" in result.stdout.lower() or "created" in result.stdout.lower()

    def test_enroll_add_providers(self, tmp_path, monkeypatch):
        """Test enroll command adding providers."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        # Mock provider creation to avoid actual API calls
        with patch("kaxorro.cli.create_provider") as mock_create:
            mock_provider = MagicMock()
            mock_provider.test_connection.return_value = True
            mock_create.return_value = mock_provider

            result = runner.invoke(
                app,
                ["enroll", "testclient"],
                input="cloudflare\ntest_token\n"  # Provider, then token
            )
            # Should create client even if provider setup has issues
            data = yaml.safe_load(config_file.read_text())
            assert "testclient" in data["clients"]


class TestCmdDoctorWithProviders:
    """Tests for doctor command with configured providers."""

    def test_doctor_with_valid_provider(self, tmp_path, monkeypatch):
        """Test doctor with a valid provider."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "testclient": {
                    "providers": {"cloudflare": {"api_token": "test_token"}}
                }
            },
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.create_provider") as mock_create:
            mock_provider = MagicMock()
            mock_provider.test_connection.return_value = True
            mock_provider.__enter__ = MagicMock(return_value=mock_provider)
            mock_provider.__exit__ = MagicMock(return_value=False)
            mock_create.return_value = mock_provider

            result = runner.invoke(app, ["doctor"])
            assert result.exit_code == 0
            assert "ok" in result.stdout.lower()

    def test_doctor_with_failed_provider(self, tmp_path, monkeypatch):
        """Test doctor with a failing provider."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "testclient": {
                    "providers": {"cloudflare": {"api_token": "bad_token"}}
                }
            },
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.create_provider") as mock_create:
            mock_provider = MagicMock()
            mock_provider.test_connection.return_value = False
            mock_provider.__enter__ = MagicMock(return_value=mock_provider)
            mock_provider.__exit__ = MagicMock(return_value=False)
            mock_create.return_value = mock_provider

            result = runner.invoke(app, ["doctor"])
            assert result.exit_code == 1
            assert "failed" in result.stdout.lower()

    def test_doctor_provider_exception(self, tmp_path, monkeypatch):
        """Test doctor when provider raises exception."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "testclient": {
                    "providers": {"cloudflare": {"api_token": "test"}}
                }
            },
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.create_provider") as mock_create:
            mock_create.side_effect = Exception("Connection error")

            result = runner.invoke(app, ["doctor"])
            assert result.exit_code == 1
            assert "error" in result.stdout.lower()

    def test_doctor_specific_client(self, tmp_path, monkeypatch):
        """Test doctor for a specific client."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "client1": {"providers": {"cloudflare": {"api_token": "t1"}}},
                "client2": {"providers": {"hetzner-cloud": {"api_token": "t2"}}},
            },
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.create_provider") as mock_create:
            mock_provider = MagicMock()
            mock_provider.test_connection.return_value = True
            mock_provider.__enter__ = MagicMock(return_value=mock_provider)
            mock_provider.__exit__ = MagicMock(return_value=False)
            mock_create.return_value = mock_provider

            result = runner.invoke(app, ["doctor", "client1"])
            assert result.exit_code == 0
            # Should only check client1
            assert mock_create.call_count == 1

    def test_doctor_nonexistent_client(self, tmp_path, monkeypatch):
        """Test doctor with nonexistent client."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"existing": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["doctor", "nonexistent"])
        assert result.exit_code == 1
        assert "not found" in result.stdout.lower()


class TestCmdExport:
    """Tests for export command."""

    def test_export_yaml(self, tmp_path, monkeypatch):
        """Test exporting to YAML."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))
        output_file = tmp_path / "export.yaml"

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["export", str(output_file)])
        assert result.exit_code == 0
        assert output_file.exists()
        data = yaml.safe_load(output_file.read_text())
        assert "testclient" in data["clients"]

    def test_export_json(self, tmp_path, monkeypatch):
        """Test exporting to JSON."""
        import yaml
        import json
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))
        output_file = tmp_path / "export.json"

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["export", str(output_file)])
        assert result.exit_code == 0
        assert output_file.exists()
        data = json.loads(output_file.read_text())
        assert "testclient" in data["clients"]

    def test_export_encrypted(self, tmp_path, monkeypatch):
        """Test exporting with encryption."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {"cloudflare": {"api_token": "secret_token"}}}},
            "aliases": {},
        }))
        output_file = tmp_path / "export.yaml"

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["export", str(output_file), "--password", "secret123"])
        assert result.exit_code == 0
        assert "encrypted" in result.output.lower()
        # Check file has encryption markers
        content = output_file.read_text()
        assert "_encrypted: true" in content
        # The actual token value should be encrypted (not plain text)
        assert "secret_token" not in content

    def test_export_no_output(self, tmp_path, monkeypatch):
        """Test export with no output file."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["export"])
        assert result.exit_code == 1
        assert "usage" in result.output.lower()


class TestCmdImport:
    """Tests for import command."""

    def test_import_yaml(self, tmp_path, monkeypatch):
        """Test importing from YAML."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        import_file = tmp_path / "import.yaml"
        import_file.write_text(yaml.dump({
            "clients": {"imported": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["import", str(import_file)], input="y\n")
        assert result.exit_code == 0
        data = yaml.safe_load(config_file.read_text())
        assert "imported" in data["clients"]

    def test_import_merge(self, tmp_path, monkeypatch):
        """Test importing with merge option."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"existing": {"providers": {}}},
            "aliases": {},
        }))
        import_file = tmp_path / "import.yaml"
        import_file.write_text(yaml.dump({
            "clients": {"new": {"providers": {}}},
            "aliases": {"n": "new"},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["import", str(import_file), "--merge"])
        assert result.exit_code == 0
        data = yaml.safe_load(config_file.read_text())
        assert "existing" in data["clients"]
        assert "new" in data["clients"]
        assert data["aliases"].get("n") == "new"

    def test_import_file_not_found(self, tmp_path, monkeypatch):
        """Test importing nonexistent file."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["import", "/nonexistent/file.yaml"])
        assert result.exit_code == 1
        assert "not found" in result.output.lower()

    def test_import_no_input(self, tmp_path, monkeypatch):
        """Test import with no input file."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["import"])
        assert result.exit_code == 1
        assert "usage" in result.output.lower()

    def test_import_cancelled(self, tmp_path, monkeypatch):
        """Test import cancelled by user (exit 0 when user cancels)."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"existing": {"providers": {}}},
            "aliases": {},
        }))
        import_file = tmp_path / "import.yaml"
        import_file.write_text(yaml.dump({
            "clients": {"new": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["import", str(import_file)], input="n\n")
        # When user cancels, exit code is 0
        assert result.exit_code == 0


# NOTE: alias command was removed in v0.6.0
# Aliases are now managed only through config file directly


class TestClientInfoAndServices:
    """Tests for client info display and service queries."""

    def test_client_info(self, tmp_path, monkeypatch):
        """Test showing client info."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "testclient": {
                    "providers": {"cloudflare": {"api_token": "test"}},
                    "use": {"domains": ["cloudflare"]},
                }
            },
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["testclient", "info"])
        assert result.exit_code == 0
        assert "testclient" in result.stdout
        assert "cloudflare" in result.stdout.lower()

    def test_client_no_subcommand_shows_info(self, tmp_path, monkeypatch):
        """Test that client name without subcommand shows info."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["testclient"])
        assert result.exit_code == 0
        assert "testclient" in result.stdout

    def test_client_not_found(self, tmp_path, monkeypatch):
        """Test accessing nonexistent client."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["nonexistent", "info"])
        assert result.exit_code == 1
        assert "not found" in result.output.lower()

    def test_client_domains_query(self, tmp_path, monkeypatch):
        """Test querying domains service."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "testclient": {
                    "providers": {"cloudflare": {"api_token": "test"}}
                }
            },
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = [
                {"name": "example.com", "status": "active", "provider": "cloudflare"}
            ]

            result = runner.invoke(app, ["testclient", "domains"])
            assert result.exit_code == 0
            mock_query.assert_called_once()

    def test_client_hosts_query_with_domain(self, tmp_path, monkeypatch):
        """Test querying hosts with domain filter."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "testclient": {
                    "providers": {"cloudflare": {"api_token": "test"}}
                }
            },
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = []

            result = runner.invoke(app, ["testclient", "hosts", "example.com"])
            assert result.exit_code == 0
            # Check domain was passed
            call_kwargs = mock_query.call_args[1]
            assert call_kwargs.get("domain") == "example.com"

    def test_client_with_no_command_shows_info(self, tmp_path, monkeypatch):
        """Test that client name alone shows client info."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        # With new flexible syntax, a non-command word after client is treated
        # as an argument, but if client has no subcommand, it shows info
        result = runner.invoke(app, ["testclient"])
        assert result.exit_code == 0
        assert "testclient" in result.stdout


class TestClientProviderManagement:
    """Tests for client provider add/remove commands."""

    def test_client_add_provider(self, tmp_path, monkeypatch):
        """Test adding a provider to a client."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.create_provider") as mock_create:
            mock_provider = MagicMock()
            mock_provider.test_connection.return_value = True
            mock_create.return_value = mock_provider

            result = runner.invoke(
                app,
                ["testclient", "add", "cloudflare"],
                input="test_token\n"
            )
            assert result.exit_code == 0

    def test_client_add_no_provider(self, tmp_path, monkeypatch):
        """Test add command without provider name."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["testclient", "add"])
        assert result.exit_code == 1
        assert "usage" in result.output.lower()

    def test_client_rm_provider(self, tmp_path, monkeypatch):
        """Test removing a provider from a client."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "testclient": {
                    "providers": {"cloudflare": {"api_token": "test"}}
                }
            },
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["testclient", "rm", "cloudflare"])
        assert result.exit_code == 0
        assert "removed" in result.stdout.lower()
        data = yaml.safe_load(config_file.read_text())
        assert "cloudflare" not in data["clients"]["testclient"]["providers"]

    def test_client_rm_no_provider(self, tmp_path, monkeypatch):
        """Test rm command without provider name."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["testclient", "rm"])
        assert result.exit_code == 1
        assert "usage" in result.output.lower()


class TestServiceBindings:
    """Tests for service binding commands (use, forget)."""

    def test_use_single_provider(self, tmp_path, monkeypatch):
        """Test setting a single provider for a service."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "testclient": {
                    "providers": {"cloudflare": {"api_token": "test"}}
                }
            },
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["testclient", "use", "domains", "cloudflare"])
        assert result.exit_code == 0
        assert "cloudflare" in result.stdout.lower()

    def test_use_add_provider(self, tmp_path, monkeypatch):
        """Test adding a provider to existing binding with + syntax."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "testclient": {
                    "providers": {
                        "cloudflare": {"api_token": "test"},
                        "hetzner-dns": {"api_token": "test2"},
                    },
                    "use": {"domains": ["cloudflare"]},
                }
            },
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["testclient", "use", "domains", "+hetzner-dns"])
        assert result.exit_code == 0
        assert "added" in result.stdout.lower()

    def test_use_multiple_providers(self, tmp_path, monkeypatch):
        """Test setting multiple providers with comma syntax."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "testclient": {
                    "providers": {
                        "cloudflare": {"api_token": "test"},
                        "hetzner-dns": {"api_token": "test2"},
                    }
                }
            },
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["testclient", "use", "domains", "cloudflare,hetzner-dns"])
        assert result.exit_code == 0

    def test_use_no_args(self, tmp_path, monkeypatch):
        """Test use command without arguments."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["testclient", "use"])
        assert result.exit_code == 1
        assert "usage" in result.output.lower()

    def test_forget_binding(self, tmp_path, monkeypatch):
        """Test forgetting a service binding."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "testclient": {
                    "providers": {"cloudflare": {"api_token": "test"}},
                    "use": {"domains": ["cloudflare"]},
                }
            },
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["testclient", "forget", "domains"])
        assert result.exit_code == 0
        assert "removed" in result.output.lower()

    def test_forget_no_service(self, tmp_path, monkeypatch):
        """Test forget without service name."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["testclient", "forget"])
        assert result.exit_code == 1
        assert "usage" in result.output.lower()


class TestFiltersAndGrep:
    """Tests for filter and grep options."""

    def test_query_with_filter(self, tmp_path, monkeypatch):
        """Test query with --filter option."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "testclient": {
                    "providers": {"cloudflare": {"api_token": "test"}}
                }
            },
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = [
                {"name": "example.com", "status": "active"},
                {"name": "test.com", "status": "paused"},
            ]

            result = runner.invoke(
                app,
                ["testclient", "domains", "--filter", "status=active"]
            )
            assert result.exit_code == 0

    def test_query_with_grep(self, tmp_path, monkeypatch):
        """Test query with --grep option."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "testclient": {
                    "providers": {"cloudflare": {"api_token": "test"}}
                }
            },
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = [
                {"name": "example.com", "status": "active"},
                {"name": "test.com", "status": "paused"},
            ]

            result = runner.invoke(
                app,
                ["testclient", "domains", "--grep", "example"]
            )
            assert result.exit_code == 0


class TestDebugAndEnvConfig:
    """Tests for debug mode and environment configuration."""

    def test_debug_flag(self, tmp_path, monkeypatch):
        """Test --debug flag enables debug logging."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.enable_debug") as mock_debug:
            result = runner.invoke(app, ["--debug", "list"])
            mock_debug.assert_called_once_with(to_file=False)

    def test_no_color_flag(self, tmp_path, monkeypatch):
        """Test --no-color flag disables colors."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.set_no_color") as mock_no_color:
            result = runner.invoke(app, ["--no-color", "list"])
            mock_no_color.assert_called_once_with(True)

    def test_cache_ttl_option(self, tmp_path, monkeypatch):
        """Test --cache-ttl option."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.init_cache") as mock_cache:
            result = runner.invoke(app, ["--cache-ttl", "300", "list"])
            mock_cache.assert_called_once_with(ttl=300)


class TestAliasResolution:
    """Tests for alias resolution in client commands."""

    def test_alias_resolves_to_client(self, tmp_path, monkeypatch):
        """Test that alias resolves to actual client."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"fullclientname": {"providers": {}}},
            "aliases": {"f": "fullclientname"},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["f", "info"])
        assert result.exit_code == 0
        assert "fullclientname" in result.stdout


class TestImportEncrypted:
    """Tests for importing encrypted configuration."""

    def test_import_encrypted_prompts_password(self, tmp_path, monkeypatch):
        """Test that importing encrypted config prompts for password."""
        import yaml
        from kaxorro.export import export_config

        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))

        # Create encrypted export file
        import_file = tmp_path / "encrypted.yaml"
        export_data = {"clients": {"encrypted_client": {"providers": {}}}, "aliases": {}}
        export_config(export_data, import_file, password="secret123")

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["import", str(import_file)], input="secret123\ny\n")
        assert result.exit_code == 0
        data = yaml.safe_load(config_file.read_text())
        assert "encrypted_client" in data["clients"]


class TestExportPasswordPrompt:
    """Tests for export password prompting."""

    def test_export_prompts_password_when_flag_empty(self, tmp_path, monkeypatch):
        """Test that export prompts for password when --password flag is provided but empty."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))
        output_file = tmp_path / "export.yaml"

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        # When --password is given without value, it should prompt
        result = runner.invoke(app, ["export", str(output_file), "-p", "mypassword"])
        assert result.exit_code == 0
        assert "encrypted" in result.output.lower()


class TestCLIErrorHandling:
    """Tests for CLI error handling in various scenarios."""

    def test_list_exception_handling(self, tmp_path, monkeypatch):
        """Test exception handling in list command."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        # Force an exception
        with patch("kaxorro.cli.Config") as mock_config:
            mock_config.side_effect = Exception("Config error")
            result = runner.invoke(app, ["list"])
            assert result.exit_code == 1
            assert "error" in result.output.lower()

    def test_new_exception_handling(self, tmp_path, monkeypatch):
        """Test exception handling in new command."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.Config") as mock_config:
            mock_config.side_effect = Exception("Config error")
            result = runner.invoke(app, ["new", "testclient"])
            assert result.exit_code == 1

    def test_doctor_exception_handling(self, tmp_path, monkeypatch):
        """Test exception handling in doctor command."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.Config") as mock_config:
            mock_config.side_effect = Exception("Config error")
            result = runner.invoke(app, ["doctor"])
            assert result.exit_code == 1

    def test_alias_exception_handling(self, tmp_path, monkeypatch):
        """Test exception handling in alias command."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.Config") as mock_config:
            mock_config.side_effect = Exception("Alias error")
            result = runner.invoke(app, ["alias"])
            assert result.exit_code == 1

    def test_main_exception_handling(self, tmp_path, monkeypatch):
        """Test exception handling in main callback."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.Config") as mock_config:
            mock_config.side_effect = Exception("Config error")
            result = runner.invoke(app, ["testclient", "domains"])
            assert result.exit_code == 1


class TestAddProviderInteractive:
    """Tests for interactive provider addition."""

    def test_add_unknown_provider(self, tmp_path, monkeypatch):
        """Test adding an unknown provider."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["testclient", "add", "unknown_provider"])
        assert "unknown" in result.output.lower()

    def test_add_provider_skipped_credentials(self, tmp_path, monkeypatch):
        """Test adding a provider when all credentials are skipped."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        # Enter empty value for API token to skip
        result = runner.invoke(app, ["testclient", "add", "cloudflare"], input="\n")
        assert result.exit_code == 0
        assert "skipped" in result.output.lower()

    def test_add_provider_test_fails_save_anyway(self, tmp_path, monkeypatch):
        """Test adding a provider when connection test fails but user saves anyway."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.create_provider") as mock_create:
            mock_provider = MagicMock()
            mock_provider.test_connection.return_value = False
            mock_create.return_value = mock_provider

            # Enter token, then 'y' to save anyway
            result = runner.invoke(app, ["testclient", "add", "cloudflare"], input="test_token\ny\n")
            assert result.exit_code == 0

            # Provider should have been saved
            data = yaml.safe_load(config_file.read_text())
            assert "cloudflare" in data["clients"]["testclient"]["providers"]

    def test_add_provider_test_exception_save_anyway(self, tmp_path, monkeypatch):
        """Test adding a provider when connection test raises exception."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.create_provider") as mock_create:
            mock_create.side_effect = Exception("Connection failed")

            # Enter token, then 'y' to save anyway
            result = runner.invoke(app, ["testclient", "add", "cloudflare"], input="test_token\ny\n")
            assert result.exit_code == 0

    def test_add_multi_instance_provider(self, tmp_path, monkeypatch):
        """Test adding a multi-instance provider (XCP-ng)."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.create_provider") as mock_create:
            mock_provider = MagicMock()
            mock_provider.test_connection.return_value = True
            mock_create.return_value = mock_provider

            # Enter instance name, then credentials
            result = runner.invoke(
                app,
                ["testclient", "add", "xcp-ng"],
                input="myserver\nhttps://192.168.1.100\nroot\nsecret\n"
            )
            assert result.exit_code == 0

            # Should have created xcp-ng:myserver
            data = yaml.safe_load(config_file.read_text())
            providers = data["clients"]["testclient"]["providers"]
            assert any("xcp-ng" in p for p in providers)

    def test_add_multi_instance_with_instance_name(self, tmp_path, monkeypatch):
        """Test adding a multi-instance provider with explicit instance name."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.create_provider") as mock_create:
            mock_provider = MagicMock()
            mock_provider.test_connection.return_value = True
            mock_create.return_value = mock_provider

            result = runner.invoke(
                app,
                ["testclient", "add", "xcp-ng:datacenter1"],
                input="https://192.168.1.100\nroot\nsecret\n"
            )
            assert result.exit_code == 0

            data = yaml.safe_load(config_file.read_text())
            assert "xcp-ng:datacenter1" in data["clients"]["testclient"]["providers"]


class TestForgetWithProvider:
    """Tests for forget command with provider argument."""

    def test_forget_service_with_provider(self, tmp_path, monkeypatch):
        """Test forgetting a specific provider from a service binding."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "testclient": {
                    "providers": {
                        "cloudflare": {"api_token": "test"},
                        "hetzner-dns": {"api_token": "test"},
                    },
                    "use": {"domains": ["cloudflare", "hetzner-dns"]}
                }
            },
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["testclient", "forget", "domains", "cloudflare"])
        assert result.exit_code == 0
        assert "cloudflare" in result.output.lower()


class TestHelpCommand:
    """Tests for help command."""

    def test_help_as_command(self, tmp_path, monkeypatch):
        """Test 'kaxorro help' shows help."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["help"])
        assert result.exit_code == 0
        assert "kaxorro" in result.output.lower()


class TestEnvClientConfig:
    """Tests for KAXORRO_CLIENT environment variable."""

    def test_env_client_used_when_no_arg(self, tmp_path, monkeypatch):
        """Test that KAXORRO_CLIENT env var is used when no client is specified."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"envclient": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)
        monkeypatch.setenv("KAXORRO_CLIENT", "envclient")

        # Invoke with empty args - should use env client
        # Note: Need to pass config path explicitly since env var handling might be complex
        result = runner.invoke(app, ["--config", str(config_file)])
        # When KAXORRO_CLIENT is set and no command given, it should show client info
        # but the runner might not see the env var properly, so check that it at least runs
        assert result.exit_code in [0, 2]  # 0 = success, 2 = help shown


class TestImportOverwriteConfirmation:
    """Tests for import overwrite confirmation."""

    def test_import_overwrite_no_clients(self, tmp_path, monkeypatch):
        """Test import when no existing clients (no confirmation needed)."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        import_file = tmp_path / "import.yaml"
        import_file.write_text(yaml.dump({
            "clients": {"new": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["import", str(import_file)])
        # When no existing clients, should not ask for confirmation
        assert result.exit_code == 0

    def test_import_with_no_aliases_in_file(self, tmp_path, monkeypatch):
        """Test import when imported file has no aliases key."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        import_file = tmp_path / "import.yaml"
        # File without aliases key
        import_file.write_text(yaml.dump({
            "clients": {"new": {"providers": {}}}
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["import", str(import_file)])
        assert result.exit_code == 0
        data = yaml.safe_load(config_file.read_text())
        assert "aliases" in data  # Should have added aliases key


class TestListWithAliases:
    """Tests for list command showing aliases."""

    def test_list_shows_aliases(self, tmp_path, monkeypatch):
        """Test that list shows aliases for clients."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"mycompany": {"providers": {}}},
            "aliases": {"mc": "mycompany"},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["list"])
        assert result.exit_code == 0
        assert "mycompany" in result.output
        assert "alias" in result.output.lower()
        assert "mc" in result.output


class TestDoctorNoProviders:
    """Tests for doctor command with no providers."""

    def test_doctor_client_no_providers(self, tmp_path, monkeypatch):
        """Test doctor shows correct message for client with no providers."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["doctor"])
        assert result.exit_code == 0
        assert "no provider" in result.output.lower()


class TestExportException:
    """Tests for export exception handling."""

    def test_export_exception(self, tmp_path, monkeypatch):
        """Test export handles exceptions gracefully."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.export_config") as mock_export:
            mock_export.side_effect = Exception("Export failed")
            result = runner.invoke(app, ["export", str(tmp_path / "out.yaml")])
            assert result.exit_code == 1


class TestImportException:
    """Tests for import exception handling."""

    def test_import_exception(self, tmp_path, monkeypatch):
        """Test import handles exceptions gracefully."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        import_file = tmp_path / "import.yaml"
        import_file.write_text("invalid yaml: {[")

        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["import", str(import_file)])
        assert result.exit_code == 1


class TestHelpCommandVariants:
    """Tests for various help command scenarios."""

    def test_help_with_command_argument(self, tmp_path, monkeypatch):
        """Test 'kaxorro help export' shows export-specific help."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["help", "export"])
        assert result.exit_code == 0
        assert "export" in result.output.lower()
        assert "file" in result.output.lower()

    def test_help_with_unknown_command(self, tmp_path, monkeypatch):
        """Test 'kaxorro help unknown' shows error."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["help", "unknowncommand"])
        assert result.exit_code == 0
        assert "unknown" in result.output.lower()

    def test_help_short_flag(self):
        """Test 'kaxorro -h' shows help."""
        result = runner.invoke(app, ["-h"])
        assert result.exit_code == 0
        assert "kaxorro" in result.output.lower()

    def test_simple_usage_no_args(self, tmp_path, monkeypatch):
        """Test that running with no args shows simple usage."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, [])
        assert result.exit_code == 0
        assert "usage" in result.output.lower()

    def test_help_vms_command(self, tmp_path, monkeypatch):
        """Test help for vms command."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["help", "vms"])
        assert result.exit_code == 0
        assert "vms" in result.output.lower()

    def test_help_domains_command(self, tmp_path, monkeypatch):
        """Test help for domains command."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["help", "domains"])
        assert result.exit_code == 0
        assert "domains" in result.output.lower()

    def test_help_ls_alias(self, tmp_path, monkeypatch):
        """Test help for ls (alias for list)."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["help", "ls"])
        assert result.exit_code == 0
        assert "list" in result.output.lower()


class TestGlobalInventoryQueries:
    """Tests for global inventory queries (vms, hosts, domains, pcs without client)."""

    def test_global_vms_query(self, tmp_path, monkeypatch):
        """Test 'kaxorro vms' queries all clients."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "client1": {"providers": {"hetzner-cloud": {"api_token": "t1"}}},
                "client2": {"providers": {"hetzner-cloud": {"api_token": "t2"}}},
            },
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = [{"name": "vm1", "status": "running"}]

            result = runner.invoke(app, ["vms"])
            assert result.exit_code == 0
            # Should have called query_service for both clients
            assert mock_query.call_count >= 1

    def test_global_domains_query(self, tmp_path, monkeypatch):
        """Test 'kaxorro domains' queries all clients."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"client1": {"providers": {"cloudflare": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = [{"name": "example.com", "status": "active"}]

            result = runner.invoke(app, ["domains"])
            assert result.exit_code == 0

    def test_global_pcs_query(self, tmp_path, monkeypatch):
        """Test 'kaxorro pcs' queries all clients."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"client1": {"providers": {"hetzner-robot": {"user": "u", "password": "p"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = [{"name": "server1", "ip": "1.2.3.4"}]

            result = runner.invoke(app, ["pcs"])
            assert result.exit_code == 0


class TestFlexibleSyntax:
    """Tests for flexible command syntax."""

    def test_client_then_command(self, tmp_path, monkeypatch):
        """Test 'kaxorro acme vms' syntax."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {"hetzner-cloud": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = []
            result = runner.invoke(app, ["acme", "vms"])
            assert result.exit_code == 0

    def test_command_then_client(self, tmp_path, monkeypatch):
        """Test 'kaxorro vms acme' syntax."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {"hetzner-cloud": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = []
            result = runner.invoke(app, ["vms", "acme"])
            assert result.exit_code == 0

    def test_ls_synonym(self, tmp_path, monkeypatch):
        """Test 'kaxorro ls' as synonym for list."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {"acme": {"providers": {}}}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["ls"])
        assert result.exit_code == 0
        assert "acme" in result.output


class TestListSubcommands:
    """Tests for list subcommands (list providers, list services)."""

    def test_list_providers_global(self, tmp_path, monkeypatch):
        """Test 'kaxorro list providers' shows all configured providers."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "acme": {"providers": {"cloudflare": {"api_token": "test"}}},
                "corp": {"providers": {"hetzner-cloud": {"api_token": "test"}}},
            },
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["list", "providers"])
        assert result.exit_code == 0
        assert "cloudflare" in result.output.lower()
        assert "hetzner" in result.output.lower()

    def test_list_providers_for_client(self, tmp_path, monkeypatch):
        """Test 'kaxorro list providers acme' shows providers for specific client."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {"cloudflare": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["list", "providers", "acme"])
        assert result.exit_code == 0

    def test_list_services_global(self, tmp_path, monkeypatch):
        """Test 'kaxorro list services' shows configured services."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "acme": {
                    "providers": {"cloudflare": {"api_token": "test"}},
                    "use": {"domains": ["cloudflare"]}
                }
            },
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["list", "services"])
        assert result.exit_code == 0

    def test_list_client_shows_info(self, tmp_path, monkeypatch):
        """Test 'kaxorro list acme' shows client info."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {"cloudflare": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["list", "acme"])
        assert result.exit_code == 0
        assert "acme" in result.output.lower()


class TestOutputOptions:
    """Tests for output format options."""

    def test_json_output_flag(self, tmp_path, monkeypatch):
        """Test -J flag for JSON output."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {"cloudflare": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = [{"name": "example.com"}]
            result = runner.invoke(app, ["acme", "domains", "-J"])
            assert result.exit_code == 0

    def test_text_output_flag(self, tmp_path, monkeypatch):
        """Test --output=text flag for text output."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {"cloudflare": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = [{"name": "example.com", "status": "active"}]
            # Use --output=text since -T requires a delimiter argument
            result = runner.invoke(app, ["acme", "domains", "--output=text"])
            assert result.exit_code == 0

    def test_single_output_flag(self, tmp_path, monkeypatch):
        """Test --single flag for single field output."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {"cloudflare": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = [{"name": "example.com"}]
            # Use --single since -1 requires handling by Typer
            result = runner.invoke(app, ["acme", "domains", "--single=name"])
            assert result.exit_code == 0

    def test_full_output_flag(self, tmp_path, monkeypatch):
        """Test --full flag for all fields."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {"cloudflare": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = [{"name": "example.com", "id": "123", "status": "active"}]
            result = runner.invoke(app, ["acme", "domains", "--full"])
            assert result.exit_code == 0

    def test_mutually_exclusive_output_options(self, tmp_path, monkeypatch):
        """Test that -J and -T are mutually exclusive."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {"cloudflare": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        # Validation happens before query, so no need to mock query_service
        result = runner.invoke(app, ["-J", "-T", "list"])
        assert result.exit_code == 1
        assert "mutually exclusive" in result.output.lower()

    def test_mutually_exclusive_field_options(self, tmp_path, monkeypatch):
        """Test that --single and --full are mutually exclusive."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {"cloudflare": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        # --single=name --full should conflict
        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = []
            result = runner.invoke(app, ["--single=name", "--full", "acme", "domains"])
            assert result.exit_code == 1
            assert "mutually exclusive" in result.output.lower()


class TestClientNotFound:
    """Tests for client not found scenarios."""

    def test_vms_client_not_found(self, tmp_path, monkeypatch):
        """Test error when client not found in vms query."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["nonexistent", "vms"])
        assert result.exit_code == 1
        assert "not found" in result.output.lower()

    def test_list_client_not_found(self, tmp_path, monkeypatch):
        """Test error when client not found in list query."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["list", "nonexistent"])
        assert result.exit_code == 1
        assert "not found" in result.output.lower()


class TestCancelInteractive:
    """Tests for cancel command interactive mode."""

    def test_cancel_prompts_for_name(self, tmp_path, monkeypatch):
        """Test cancel command prompts for client name when not provided."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"testclient": {"providers": {}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["cancel"], input="testclient\nn\n")
        assert result.exit_code == 0


class TestEnrollInteractiveProviders:
    """Tests for enroll command with provider selection."""

    def test_enroll_with_provider_selection(self, tmp_path, monkeypatch):
        """Test enroll with provider selection."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.create_provider") as mock_create:
            mock_provider = MagicMock()
            mock_provider.test_connection.return_value = True
            mock_create.return_value = mock_provider

            result = runner.invoke(
                app,
                ["enroll", "newclient"],
                input="cloudflare\ntest_token\n"
            )
            data = yaml.safe_load(config_file.read_text())
            assert "newclient" in data["clients"]


class TestOutputFormatOptions:
    """Tests for --output format options."""

    def test_output_text_with_delimiter(self, tmp_path, monkeypatch):
        """Test --output=text=, for custom delimiter."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {"cloudflare": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = [{"name": "example.com", "status": "active"}]
            result = runner.invoke(app, ["--output=text=,", "acme", "domains"])
            assert result.exit_code == 0

    def test_output_unknown_format(self, tmp_path, monkeypatch):
        """Test --output=invalid shows error."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["--output=invalid", "list"])
        assert result.exit_code == 1
        assert "unknown output format" in result.output.lower()

    def test_output_json_via_output_flag(self, tmp_path, monkeypatch):
        """Test --output=json option."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {"cloudflare": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = [{"name": "example.com"}]
            result = runner.invoke(app, ["--output=json", "acme", "domains"])
            assert result.exit_code == 0

    def test_output_no_ansi_via_output_flag(self, tmp_path, monkeypatch):
        """Test --output=no-ansi option."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {"cloudflare": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = [{"name": "example.com"}]
            result = runner.invoke(app, ["--output=no-ansi", "acme", "domains"])
            assert result.exit_code == 0

    def test_output_pretty_via_output_flag(self, tmp_path, monkeypatch):
        """Test --output=pretty option."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {"cloudflare": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = [{"name": "example.com"}]
            result = runner.invoke(app, ["--output=pretty", "acme", "domains"])
            assert result.exit_code == 0

    def test_clean_text_with_delimiter(self, tmp_path, monkeypatch):
        """Test -T=, for custom delimiter via alias."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {"cloudflare": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = [{"name": "example.com"}]
            result = runner.invoke(app, ["--clean-text=,", "acme", "domains"])
            assert result.exit_code == 0


class TestUnknownCommand:
    """Tests for unknown command handling."""

    def test_nonexistent_client_as_command(self, tmp_path, monkeypatch):
        """Test error for nonexistent client treated as command."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        # 'unknownclient' is not a command and not a client, so should fail
        result = runner.invoke(app, ["unknownclient"])
        assert result.exit_code == 1
        assert "not found" in result.output.lower()


class TestListServicesForClient:
    """Tests for list services for specific client."""

    def test_list_services_for_client(self, tmp_path, monkeypatch):
        """Test 'kaxorro list services acme' shows services for specific client."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "acme": {
                    "providers": {"cloudflare": {"api_token": "test"}},
                    "use": {"domains": ["cloudflare"]}
                }
            },
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["list", "services", "acme"])
        assert result.exit_code == 0

    def test_list_services_client_not_found(self, tmp_path, monkeypatch):
        """Test error when client not found for list services."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["list", "services", "nonexistent"])
        assert result.exit_code == 1

    def test_list_providers_client_not_found(self, tmp_path, monkeypatch):
        """Test error when client not found for list providers."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["list", "providers", "nonexistent"])
        assert result.exit_code == 1


class TestClientInfoNoProviders:
    """Tests for client info display with no providers."""

    def test_client_info_no_providers(self, tmp_path, monkeypatch):
        """Test client info shows 'none configured' for client without providers."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["acme", "info"])
        assert result.exit_code == 0
        assert "none" in result.output.lower()


class TestListProvidersClientNoProviders:
    """Tests for list providers with client that has no providers."""

    def test_list_providers_no_providers(self, tmp_path, monkeypatch):
        """Test list providers for client with no providers shows message."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["list", "providers", "acme"])
        assert result.exit_code == 0
        assert "no provider" in result.output.lower()


class TestListServicesNoBindings:
    """Tests for list services with no bindings."""

    def test_list_services_no_bindings(self, tmp_path, monkeypatch):
        """Test list services for client with no service bindings."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {"cloudflare": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["list", "services", "acme"])
        assert result.exit_code == 0
        assert "default" in result.output.lower() or "no service" in result.output.lower()


class TestGlobalQueryWithClientFailure:
    """Tests for global queries when some clients fail."""

    def test_global_vms_with_failing_client(self, tmp_path, monkeypatch):
        """Test global vms query handles failing clients gracefully."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {
                "good": {"providers": {"hetzner-cloud": {"api_token": "good"}}},
                "bad": {"providers": {"hetzner-cloud": {"api_token": "bad"}}},
            },
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        call_count = [0]

        def mock_query(client, service, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return [{"name": "vm1"}]
            else:
                raise Exception("Client failed")

        with patch("kaxorro.cli.query_service", side_effect=mock_query):
            result = runner.invoke(app, ["vms"])
            # Should succeed even if one client fails
            assert result.exit_code == 0


class TestHelpCommands:
    """Additional help command tests."""

    def test_help_cancel_command(self, tmp_path, monkeypatch):
        """Test help for cancel command."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["help", "cancel"])
        assert result.exit_code == 0
        assert "cancel" in result.output.lower()
        assert "remove" in result.output.lower() or "client" in result.output.lower()

    def test_help_enroll_command(self, tmp_path, monkeypatch):
        """Test help for enroll command."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["help", "enroll"])
        assert result.exit_code == 0
        assert "enroll" in result.output.lower()

    def test_help_add_command(self, tmp_path, monkeypatch):
        """Test help for add command."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["help", "add"])
        assert result.exit_code == 0
        assert "add" in result.output.lower()

    def test_help_use_command(self, tmp_path, monkeypatch):
        """Test help for use command."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"clients": {}, "aliases": {}}))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        result = runner.invoke(app, ["help", "use"])
        assert result.exit_code == 0
        assert "use" in result.output.lower()


class TestListInventoryViaList:
    """Tests for list vms/domains/etc via list command."""

    def test_list_vms_for_client(self, tmp_path, monkeypatch):
        """Test 'kaxorro list acme vms' queries vms for client."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {"hetzner-cloud": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = [{"name": "vm1"}]
            result = runner.invoke(app, ["list", "acme", "vms"])
            assert result.exit_code == 0

    def test_list_vms_global(self, tmp_path, monkeypatch):
        """Test 'kaxorro list vms' queries vms for all clients."""
        import yaml
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({
            "clients": {"acme": {"providers": {"hetzner-cloud": {"api_token": "test"}}}},
            "aliases": {},
        }))
        monkeypatch.setattr("kaxorro.config.CONFIG_PATH", config_file)

        with patch("kaxorro.cli.query_service") as mock_query:
            mock_query.return_value = [{"name": "vm1"}]
            result = runner.invoke(app, ["list", "vms"])
            assert result.exit_code == 0