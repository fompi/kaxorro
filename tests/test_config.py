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


class TestValidateProviderCredentials:
    """Tests for credential validation."""

    def test_validate_unknown_provider(self):
        """Test that unknown provider returns empty list (can't validate)."""
        from kaxorro.config import validate_provider_credentials
        missing = validate_provider_credentials("unknown-provider", {})
        assert missing == []

    def test_validate_cloudflare_missing_token(self):
        """Test that missing cloudflare token is detected."""
        from kaxorro.config import validate_provider_credentials
        missing = validate_provider_credentials("cloudflare", {})
        assert "api_token" in missing

    def test_validate_cloudflare_with_token(self):
        """Test that cloudflare with token passes validation."""
        from kaxorro.config import validate_provider_credentials
        missing = validate_provider_credentials("cloudflare", {"api_token": "test"})
        assert missing == []

    def test_validate_xcp_ng_optional_user(self):
        """Test that XCP-ng user is optional (defaults to root)."""
        from kaxorro.config import validate_provider_credentials
        # User is optional, but url and password are required
        missing = validate_provider_credentials("xcp-ng", {"url": "test", "password": "test"})
        assert "user" not in missing


class TestConfigServiceBindings:
    """Tests for service binding operations."""

    def test_set_use(self, sample_config):
        """Test setting service binding."""
        config = Config(config_path=sample_config)
        config.set_use("test-client", "vms", ["hetzner-cloud"])

        client = config.get_client("test-client")
        assert client.use.get("vms") == ["hetzner-cloud"]

    def test_add_use(self, sample_config):
        """Test adding to service binding."""
        config = Config(config_path=sample_config)
        # domains is already bound to cloudflare
        config.add_use("test-client", "domains", "hetzner-dns")

        client = config.get_client("test-client")
        assert "cloudflare" in client.use.get("domains", [])
        assert "hetzner-dns" in client.use.get("domains", [])

    def test_add_use_new_service(self, sample_config):
        """Test adding to a new service binding."""
        config = Config(config_path=sample_config)
        config.add_use("test-client", "vms", "hetzner-cloud")

        client = config.get_client("test-client")
        assert client.use.get("vms") == ["hetzner-cloud"]

    def test_add_use_duplicate(self, sample_config):
        """Test that adding duplicate provider doesn't create duplicates."""
        config = Config(config_path=sample_config)
        # domains already has cloudflare
        config.add_use("test-client", "domains", "cloudflare")

        client = config.get_client("test-client")
        # Should not have duplicates
        assert client.use.get("domains", []).count("cloudflare") == 1

    def test_forget_use_provider(self, sample_config):
        """Test forgetting specific provider from binding."""
        config = Config(config_path=sample_config)
        # First add multiple providers
        config.add_use("test-client", "domains", "hetzner-dns")

        # Now forget cloudflare
        config.forget_use("test-client", "domains", "cloudflare")

        client = config.get_client("test-client")
        assert "cloudflare" not in client.use.get("domains", [])
        assert "hetzner-dns" in client.use.get("domains", [])

    def test_forget_use_entire_binding(self, sample_config):
        """Test forgetting entire service binding."""
        config = Config(config_path=sample_config)
        config.forget_use("test-client", "domains")

        client = config.get_client("test-client")
        assert "domains" not in client.use

    def test_forget_use_last_provider_removes_binding(self, sample_config):
        """Test that forgetting last provider removes the binding."""
        config = Config(config_path=sample_config)
        # domains only has cloudflare
        config.forget_use("test-client", "domains", "cloudflare")

        client = config.get_client("test-client")
        # Binding should be completely removed
        assert "domains" not in client.use


class TestConfigClientNotFound:
    """Tests for ClientNotFoundError handling."""

    def test_add_provider_client_not_found(self, temp_config):
        """Test add_provider raises error for missing client."""
        from kaxorro.exceptions import ClientNotFoundError
        config = Config(config_path=temp_config)

        with pytest.raises(ClientNotFoundError):
            config.add_provider("nonexistent", "cloudflare", {"api_token": "test"})

    def test_remove_provider_client_not_found(self, temp_config):
        """Test remove_provider raises error for missing client."""
        from kaxorro.exceptions import ClientNotFoundError
        config = Config(config_path=temp_config)

        with pytest.raises(ClientNotFoundError):
            config.remove_provider("nonexistent", "cloudflare")

    def test_set_use_client_not_found(self, temp_config):
        """Test set_use raises error for missing client."""
        from kaxorro.exceptions import ClientNotFoundError
        config = Config(config_path=temp_config)

        with pytest.raises(ClientNotFoundError):
            config.set_use("nonexistent", "domains", ["cloudflare"])

    def test_add_use_client_not_found(self, temp_config):
        """Test add_use raises error for missing client."""
        from kaxorro.exceptions import ClientNotFoundError
        config = Config(config_path=temp_config)

        with pytest.raises(ClientNotFoundError):
            config.add_use("nonexistent", "domains", "cloudflare")

    def test_forget_use_client_not_found(self, temp_config):
        """Test forget_use raises error for missing client."""
        from kaxorro.exceptions import ClientNotFoundError
        config = Config(config_path=temp_config)

        with pytest.raises(ClientNotFoundError):
            config.forget_use("nonexistent", "domains")

    def test_set_alias_client_not_found(self, temp_config):
        """Test set_alias raises error for missing target client."""
        from kaxorro.exceptions import ClientNotFoundError
        config = Config(config_path=temp_config)

        with pytest.raises(ClientNotFoundError):
            config.set_alias("alias", "nonexistent")


class TestClientConfigProviderCredentials:
    """Tests for ClientConfig.get_provider_credentials."""

    def test_get_credentials_success(self, sample_config):
        """Test getting credentials for existing provider."""
        config = Config(config_path=sample_config)
        client = config.get_client("test-client")

        creds = client.get_provider_credentials("cloudflare")
        assert "api_token" in creds

    def test_get_credentials_not_configured(self, sample_config):
        """Test getting credentials for non-existent provider raises error."""
        from kaxorro.exceptions import ProviderNotConfiguredError
        config = Config(config_path=sample_config)
        client = config.get_client("test-client")

        with pytest.raises(ProviderNotConfiguredError):
            client.get_provider_credentials("hetzner-cloud")


class TestConfigGetClientInfo:
    """Tests for get_client_info method."""

    def test_get_client_info(self, sample_config):
        """Test getting detailed client info."""
        config = Config(config_path=sample_config)
        info = config.get_client_info("test-client")

        assert info["name"] == "test-client"
        assert "providers" in info
        assert "cloudflare" in info["providers"]
        assert "name" in info["providers"]["cloudflare"]
        assert "services" in info["providers"]["cloudflare"]


class TestCredentialValidationError:
    """Tests for credential validation error handling."""

    def test_add_provider_missing_credentials(self, sample_config):
        """Test adding provider with missing credentials raises error."""
        from kaxorro.config import CredentialValidationError
        config = Config(config_path=sample_config)

        with pytest.raises(CredentialValidationError) as exc_info:
            config.add_provider("test-client", "cloudflare", {})
        assert "api_token" in str(exc_info.value)

    def test_add_provider_skip_validation(self, sample_config):
        """Test adding provider with validation skipped."""
        config = Config(config_path=sample_config)
        # Should not raise even with empty credentials
        config.add_provider("test-client", "cloudflare", {}, validate=False)

        client = config.get_client("test-client")
        assert "cloudflare" in client.providers


class TestConfigRemoveProvider:
    """Tests for removing provider and its bindings."""

    def test_remove_provider_also_removes_bindings(self, sample_config):
        """Test that removing provider also removes it from use bindings."""
        config = Config(config_path=sample_config)

        # cloudflare is bound to domains
        client = config.get_client("test-client")
        assert "cloudflare" in client.use.get("domains", [])

        # Remove cloudflare provider
        config.remove_provider("test-client", "cloudflare")

        # Should be removed from both providers and bindings
        client = config.get_client("test-client")
        assert "cloudflare" not in client.providers
        assert "cloudflare" not in client.use.get("domains", [])
