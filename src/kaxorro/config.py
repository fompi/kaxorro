"""Configuration management for kaxorro.

This module handles all configuration-related functionality including:
- Loading and saving the YAML configuration file
- Managing clients and their providers
- Service bindings (which provider to use for each service)
- Client aliases
- Environment variable configuration

The configuration file is stored at ~/.kaxorro.yaml with permissions 0600.

Example:
    >>> from kaxorro.config import Config
    >>> config = Config()
    >>> config.create_client("acme")
    >>> config.add_provider("acme", "cloudflare", {"api_token": "xxx"})
    >>> client = config.get_client("acme")

Configuration File Structure:
    ```yaml
    clients:
      acme:
        providers:
          cloudflare:
            api_token: "xxx"
        use:
          domains:
            - cloudflare
    aliases:
      a: acme
    ```

Environment Variables:
    KAXORRO_DEBUG: Enable debug mode ("1" to enable)
    KAXORRO_CLIENT: Default client name
    KAXORRO_CONFIG: Path to configuration file
    KAXORRO_CACHE_TTL: Cache TTL in seconds
    KAXORRO_CONFIRM: Confirmation mode (always/never/ask)
    NO_COLOR: Disable colored output
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from .exceptions import (
    ClientNotFoundError,
    ConfigError,
    ConfigNotFoundError,
    ProviderNotConfiguredError,
    ServiceNotAvailableError,
)
from .registry import PROVIDERS, providers_for_service, get_base_provider_id


class CredentialValidationError(ConfigError):
    """Missing or invalid credentials for a provider.

    Raised when attempting to add a provider without all required credentials.

    Example:
        >>> config.add_provider("acme", "cloudflare", {})
        CredentialValidationError: Missing required credentials for cloudflare: api_token
    """

    pass


def validate_provider_credentials(provider_id: str, credentials: Dict[str, str]) -> List[str]:
    """
    Validate that all required credentials are present for a provider.

    Args:
        provider_id: The provider ID (e.g., "cloudflare", "xcp-ng:server1")
        credentials: The credentials dictionary to validate

    Returns:
        List of missing credential names (empty if all present)
    """
    base_id = get_base_provider_id(provider_id)
    if base_id not in PROVIDERS:
        return []  # Unknown provider, can't validate

    required = PROVIDERS[base_id].get("credentials", [])
    missing = []

    for cred in required:
        value = credentials.get(cred, "")
        # Check if credential is missing or empty (except for optional ones with defaults)
        if not value and cred not in _get_optional_credentials(base_id):
            missing.append(cred)

    return missing


def _get_optional_credentials(provider_id: str) -> set:
    """Get set of optional credentials for a provider.

    Some providers have credentials that are optional because they have
    sensible defaults. This function returns those optional credentials.

    Args:
        provider_id: Base provider ID (e.g., "xcp-ng", not "xcp-ng:server1").

    Returns:
        Set of credential names that are optional for this provider.
    """
    optional = {
        "xcp-ng": {"user"},  # Defaults to "root"
        "aws-route53": {"region"},  # Defaults to "us-east-1"
    }
    return optional.get(provider_id, set())


CONFIG_PATH = Path.home() / ".kaxorro.yaml"
"""Default configuration file path."""

KAXORRO_DIR = Path.home() / ".kaxorro"
"""Kaxorro data directory (cache, logs, etc.)."""


def get_env_config() -> Dict[str, Any]:
    """Read configuration from environment variables.

    Returns:
        Dictionary with environment configuration:
            - debug: Whether debug mode is enabled
            - client: Default client name
            - config_path: Path to configuration file
            - no_color: Whether to disable colored output
            - cache_ttl: Cache TTL in seconds
    """
    return {
        "debug": os.getenv("KAXORRO_DEBUG", "0") == "1",
        "client": os.getenv("KAXORRO_CLIENT"),
        "config_path": os.getenv("KAXORRO_CONFIG"),
        "no_color": os.getenv("NO_COLOR") is not None or os.getenv("KAXORRO_NO_COLOR") == "1",
        "cache_ttl": int(os.getenv("KAXORRO_CACHE_TTL", "300")),
    }


def get_confirm_mode() -> str:
    """Get confirmation mode from environment.

    Returns:
        One of: 'always', 'never', 'ask' (default)

    Environment variable KAXORRO_CONFIRM can be:
        - 'always': Always ask for confirmation
        - 'never': Never ask for confirmation
        - 'ask': Ask for confirmation (default behavior)
    """
    mode = os.getenv("KAXORRO_CONFIRM", "ask").lower()
    if mode in ("always", "never", "ask"):
        return mode
    return "ask"


@dataclass
class ClientConfig:
    """Configuration for a single client.

    A client groups multiple providers together and defines which
    provider to use for each service type.

    Attributes:
        name: Client name (e.g., "acme").
        providers: Dict mapping provider ID to credentials.
        use: Dict mapping service name to list of provider IDs.

    Example:
        >>> client = ClientConfig(
        ...     name="acme",
        ...     providers={"cloudflare": {"api_token": "xxx"}},
        ...     use={"domains": ["cloudflare"]}
        ... )
        >>> client.get_providers_for_service("domains")
        ['cloudflare']
    """

    name: str
    providers: Dict[str, Dict[str, str]] = field(default_factory=dict)
    use: Dict[str, List[str]] = field(default_factory=dict)

    def get_providers_for_service(self, service: str) -> List[str]:
        """Get providers to use for a service.

        If explicit bindings exist in `use`, returns those providers.
        Otherwise, returns all configured providers that support the service.

        Args:
            service: Service name (domains, hosts, vms, pcs).

        Returns:
            List of provider IDs to use for this service.
        """
        # If explicit binding exists, use it
        if service in self.use:
            return self.use[service]

        # Otherwise, use all configured providers that support this service
        available = providers_for_service(service)
        result = []
        for p in self.providers.keys():
            # Handle multi-instance providers (e.g., "xcp-ng:myserver")
            base_id = get_base_provider_id(p)
            if base_id in available:
                result.append(p)
        return result

    def has_provider(self, provider: str) -> bool:
        """Check if provider is configured.

        Args:
            provider: Provider ID to check.

        Returns:
            True if provider is configured, False otherwise.
        """
        return provider in self.providers

    def get_provider_credentials(self, provider: str) -> Dict[str, str]:
        """Get credentials for a provider.

        Args:
            provider: Provider ID.

        Returns:
            Dictionary of credentials for the provider.

        Raises:
            ProviderNotConfiguredError: If provider is not configured.
        """
        if provider not in self.providers:
            raise ProviderNotConfiguredError(
                f"Provider '{provider}' not configured for client '{self.name}'"
            )
        return self.providers[provider]


class Config:
    """Main configuration handler.

    This class manages the kaxorro configuration file, providing methods
    to create, read, update, and delete clients and their providers.

    The configuration is automatically loaded on instantiation and
    saved after each modification.

    Attributes:
        config_path: Path to the configuration file.

    Example:
        >>> config = Config()
        >>> config.create_client("acme")
        >>> config.add_provider("acme", "cloudflare", {"api_token": "xxx"})
        >>> config.list_clients()
        ['acme']
    """

    def __init__(self, config_path: Optional[Path] = None):
        """Initialize configuration handler.

        Args:
            config_path: Path to config file. Defaults to ~/.kaxorro.yaml.
        """
        self.config_path = config_path or CONFIG_PATH
        self._data: Dict[str, Any] = {"clients": {}}
        self._load()

    def _load(self) -> None:
        """Load configuration from YAML file.

        Creates empty structure if file doesn't exist or is empty.
        """
        if self.config_path.exists():
            with open(self.config_path) as f:
                self._data = yaml.safe_load(f) or {"clients": {}}
            if "clients" not in self._data:
                self._data["clients"] = {}
            if "aliases" not in self._data:
                self._data["aliases"] = {}

    def _save(self) -> None:
        """Save configuration to YAML file.

        Creates parent directories if needed and sets file permissions to 0600.
        """
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.config_path, "w") as f:
            yaml.dump(self._data, f, default_flow_style=False, sort_keys=False)
        self.config_path.chmod(0o600)

    def exists(self) -> bool:
        """Check if config file exists.

        Returns:
            True if configuration file exists, False otherwise.
        """
        return self.config_path.exists()

    def get_client(self, name: str) -> ClientConfig:
        """Get configuration for a specific client.

        Args:
            name: Client name.

        Returns:
            ClientConfig instance for the client.

        Raises:
            ClientNotFoundError: If client doesn't exist.
        """
        clients = self._data.get("clients", {})

        if name not in clients:
            available = ", ".join(clients.keys()) if clients else "none"
            raise ClientNotFoundError(
                f"Client '{name}' not found. Available: {available}"
            )

        client_data = clients[name]

        return ClientConfig(
            name=name,
            providers=client_data.get("providers", {}),
            use=client_data.get("use", {}),
        )

    def list_clients(self) -> List[str]:
        """List all configured clients.

        Returns:
            List of client names.
        """
        return list(self._data.get("clients", {}).keys())

    def client_exists(self, name: str) -> bool:
        """Check if client exists.

        Args:
            name: Client name to check.

        Returns:
            True if client exists, False otherwise.
        """
        return name in self._data.get("clients", {})

    def create_client(self, name: str) -> None:
        """Create a new client.

        Creates an empty client with no providers or bindings.
        Does nothing if client already exists.

        Args:
            name: Name for the new client.
        """
        if "clients" not in self._data:
            self._data["clients"] = {}
        if name not in self._data["clients"]:
            self._data["clients"][name] = {"providers": {}, "use": {}}
            self._save()

    def delete_client(self, name: str) -> None:
        """Delete a client.

        Removes the client and all its providers and bindings.
        Does nothing if client doesn't exist.

        Args:
            name: Name of client to delete.
        """
        if name in self._data.get("clients", {}):
            del self._data["clients"][name]
            self._save()

    def add_provider(
        self, client: str, provider: str, credentials: Dict[str, str], validate: bool = True
    ) -> None:
        """Add a provider to a client.

        Args:
            client: Client name
            provider: Provider ID
            credentials: Provider credentials
            validate: Whether to validate credentials (default: True)

        Raises:
            ClientNotFoundError: If client doesn't exist
            CredentialValidationError: If required credentials are missing
        """
        if client not in self._data.get("clients", {}):
            raise ClientNotFoundError(f"Client '{client}' not found")

        if validate:
            missing = validate_provider_credentials(provider, credentials)
            if missing:
                raise CredentialValidationError(
                    f"Missing required credentials for {provider}: {', '.join(missing)}"
                )

        self._data["clients"][client]["providers"][provider] = credentials
        self._save()

    def remove_provider(self, client: str, provider: str) -> None:
        """Remove a provider from a client.

        Also removes the provider from any service bindings.

        Args:
            client: Client name.
            provider: Provider ID to remove.

        Raises:
            ClientNotFoundError: If client doesn't exist.
        """
        if client not in self._data.get("clients", {}):
            raise ClientNotFoundError(f"Client '{client}' not found")

        providers = self._data["clients"][client].get("providers", {})
        if provider in providers:
            del providers[provider]

        # Also remove from use bindings
        use = self._data["clients"][client].get("use", {})
        for service, bound_providers in list(use.items()):
            if provider in bound_providers:
                bound_providers.remove(provider)
                if not bound_providers:
                    del use[service]

        self._save()

    def set_use(self, client: str, service: str, providers: List[str]) -> None:
        """Set which providers to use for a service.

        Replaces any existing binding for the service.

        Args:
            client: Client name.
            service: Service name (domains, hosts, vms, pcs).
            providers: List of provider IDs to use for this service.

        Raises:
            ClientNotFoundError: If client doesn't exist.
        """
        if client not in self._data.get("clients", {}):
            raise ClientNotFoundError(f"Client '{client}' not found")

        if "use" not in self._data["clients"][client]:
            self._data["clients"][client]["use"] = {}

        self._data["clients"][client]["use"][service] = providers
        self._save()

    def add_use(self, client: str, service: str, provider: str) -> None:
        """Add a provider to a service binding.

        Adds the provider to existing binding, or creates new binding.
        Does nothing if provider already in binding.

        Args:
            client: Client name.
            service: Service name (domains, hosts, vms, pcs).
            provider: Provider ID to add.

        Raises:
            ClientNotFoundError: If client doesn't exist.
        """
        if client not in self._data.get("clients", {}):
            raise ClientNotFoundError(f"Client '{client}' not found")

        if "use" not in self._data["clients"][client]:
            self._data["clients"][client]["use"] = {}

        use = self._data["clients"][client]["use"]
        if service not in use:
            use[service] = []

        if provider not in use[service]:
            use[service].append(provider)

        self._save()

    def forget_use(self, client: str, service: str, provider: Optional[str] = None) -> None:
        """Remove a service binding or a provider from a binding.

        If provider is specified, removes only that provider from the binding.
        If provider is None, removes the entire binding.

        Args:
            client: Client name.
            service: Service name (domains, hosts, vms, pcs).
            provider: Provider ID to remove, or None to remove entire binding.

        Raises:
            ClientNotFoundError: If client doesn't exist.
        """
        if client not in self._data.get("clients", {}):
            raise ClientNotFoundError(f"Client '{client}' not found")

        use = self._data["clients"][client].get("use", {})

        if provider:
            # Remove specific provider from service
            if service in use and provider in use[service]:
                use[service].remove(provider)
                if not use[service]:
                    del use[service]
        else:
            # Remove entire binding
            if service in use:
                del use[service]

        self._save()

    def get_client_info(self, name: str) -> Dict[str, Any]:
        """Get detailed info about a client.

        Args:
            name: Client name.

        Returns:
            Dictionary with:
                - name: Client name
                - providers: Dict of provider info (name, services)
                - use: Service bindings

        Raises:
            ClientNotFoundError: If client doesn't exist.
        """
        client = self.get_client(name)

        # Build provider info with services
        provider_info = {}
        for provider_id in client.providers.keys():
            # Handle multi-instance providers (e.g., "xcp-ng:myserver")
            base_id = get_base_provider_id(provider_id)
            if base_id in PROVIDERS:
                provider_info[provider_id] = {
                    "name": PROVIDERS[base_id]["name"],
                    "services": PROVIDERS[base_id]["services"],
                }

        return {
            "name": name,
            "providers": provider_info,
            "use": client.use,
        }

    # =========================================================================
    # ALIASES
    # =========================================================================

    def resolve_alias(self, name: str) -> str:
        """Resolve alias to real client name.

        If name is an alias, returns the target client name.
        If name is not an alias, returns name unchanged.

        Args:
            name: Alias or client name.

        Returns:
            Resolved client name.
        """
        return self._data.get("aliases", {}).get(name, name)

    def set_alias(self, alias: str, client: str) -> None:
        """Create alias for client.

        Args:
            alias: Alias name.
            client: Target client name.

        Raises:
            ClientNotFoundError: If target client doesn't exist.
        """
        if client not in self._data.get("clients", {}):
            raise ClientNotFoundError(f"Client '{client}' not found")
        if "aliases" not in self._data:
            self._data["aliases"] = {}
        self._data["aliases"][alias] = client
        self._save()

    def remove_alias(self, alias: str) -> None:
        """Remove alias.

        Does nothing if alias doesn't exist.

        Args:
            alias: Alias name to remove.
        """
        if alias in self._data.get("aliases", {}):
            del self._data["aliases"][alias]
            self._save()

    def list_aliases(self) -> Dict[str, str]:
        """List all aliases.

        Returns:
            Dictionary mapping alias names to client names.
        """
        return self._data.get("aliases", {})
