"""Tests for configuration module."""

import pytest
from pathlib import Path

from kaxorro.config import Config, ClientConfig, get_env_config


class TestConfig:
    """Tests for Config class."""

    def test_create_client(self, temp_config):
        """Test creating a new client."""
        config = Config(config_path=temp_config)
        config.create_client("new-client")

        assert config.client_exists("new-client")
        assert "new-client" in config.list_clients()

    def test_delete_client(self, sample_config):
        """Test deleting a client."""
        config = Config(config_path=sample_config)
        assert config.client_exists("test-client")

        config.delete_client("test-client")
        assert not config.client_exists("test-client")

    def test_get_client(self, sample_config):
        """Test getting client configuration."""
        config = Config(config_path=sample_config)
        client = config.get_client("test-client")

        assert isinstance(client, ClientConfig)
        assert client.name == "test-client"
        assert "cloudflare" in client.providers

    def test_get_client_not_found(self, temp_config):
        """Test getting non-existent client raises error."""
        config = Config(config_path=temp_config)

        with pytest.raises(Exception) as exc_info:
            config.get_client("nonexistent")

        assert "not found" in str(exc_info.value).lower()

    def test_add_provider(self, sample_config):
        """Test adding a provider to a client."""
        config = Config(config_path=sample_config)
        config.add_provider("test-client", "hetzner-cloud", {"token": "new_token"})

        client = config.get_client("test-client")
        assert "hetzner-cloud" in client.providers

    def test_remove_provider(self, sample_config):
        """Test removing a provider from a client."""
        config = Config(config_path=sample_config)
        config.remove_provider("test-client", "cloudflare")

        client = config.get_client("test-client")
        assert "cloudflare" not in client.providers


class TestAliases:
    """Tests for alias functionality."""

    def test_set_alias(self, sample_config):
        """Test setting an alias."""
        config = Config(config_path=sample_config)
        config.set_alias("ac", "another-client")

        assert config.resolve_alias("ac") == "another-client"

    def test_resolve_alias(self, sample_config):
        """Test resolving an alias."""
        config = Config(config_path=sample_config)

        # Existing alias
        assert config.resolve_alias("tc") == "test-client"

        # Non-alias returns itself
        assert config.resolve_alias("test-client") == "test-client"

    def test_remove_alias(self, sample_config):
        """Test removing an alias."""
        config = Config(config_path=sample_config)
        config.remove_alias("tc")

        assert config.resolve_alias("tc") == "tc"  # Returns itself when not found

    def test_list_aliases(self, sample_config):
        """Test listing aliases."""
        config = Config(config_path=sample_config)
        aliases = config.list_aliases()

        assert "tc" in aliases
        assert aliases["tc"] == "test-client"


class TestClientConfig:
    """Tests for ClientConfig class."""

    def test_get_providers_for_service_explicit(self, sample_config):
        """Test getting providers with explicit binding."""
        config = Config(config_path=sample_config)
        client = config.get_client("test-client")

        providers = client.get_providers_for_service("domains")
        assert providers == ["cloudflare"]

    def test_get_providers_for_service_auto(self, sample_config):
        """Test getting providers with auto-detection."""
        config = Config(config_path=sample_config)

        # Add a provider without explicit use binding
        config.add_provider("test-client", "hetzner-cloud", {"token": "tok"})

        client = config.get_client("test-client")
        # Should auto-detect hetzner-cloud for vms
        providers = client.get_providers_for_service("vms")
        assert "hetzner-cloud" in providers

    def test_has_provider(self, sample_config):
        """Test checking if provider exists."""
        config = Config(config_path=sample_config)
        client = config.get_client("test-client")

        assert client.has_provider("cloudflare")
        assert not client.has_provider("aws-route53")


class TestEnvConfig:
    """Tests for environment configuration."""

    def test_get_env_config_defaults(self, monkeypatch):
        """Test default env config values."""
        # Clear any existing env vars
        monkeypatch.delenv("KAXORRO_DEBUG", raising=False)
        monkeypatch.delenv("KAXORRO_CLIENT", raising=False)

        env = get_env_config()

        assert env["debug"] is False
        assert env["client"] is None
        assert env["cache_ttl"] == 300

    def test_get_env_config_with_vars(self, monkeypatch):
        """Test env config with variables set."""
        monkeypatch.setenv("KAXORRO_DEBUG", "1")
        monkeypatch.setenv("KAXORRO_CLIENT", "my-client")
        monkeypatch.setenv("KAXORRO_CACHE_TTL", "600")

        env = get_env_config()

        assert env["debug"] is True
        assert env["client"] == "my-client"
        assert env["cache_ttl"] == 600

    def test_no_color_env(self, monkeypatch):
        """Test NO_COLOR standard env var."""
        monkeypatch.setenv("NO_COLOR", "1")

        env = get_env_config()
        assert env["no_color"] is True
