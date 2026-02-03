"""Configuration management for kaxorro."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from .exceptions import (
    ClientNotFoundError,
    ConfigNotFoundError,
    ProviderNotConfiguredError,
    ServiceNotAvailableError,
)
from .registry import PROVIDERS, providers_for_service, get_base_provider_id

CONFIG_PATH = Path.home() / ".kaxorro.yaml"
KAXORRO_DIR = Path.home() / ".kaxorro"


def get_env_config() -> Dict[str, Any]:
    """Read configuration from environment variables."""
    return {
        "debug": os.getenv("KAXORRO_DEBUG", "0") == "1",
        "client": os.getenv("KAXORRO_CLIENT"),
        "config_path": os.getenv("KAXORRO_CONFIG"),
        "no_color": os.getenv("NO_COLOR") is not None or os.getenv("KAXORRO_NO_COLOR") == "1",
        "cache_ttl": int(os.getenv("KAXORRO_CACHE_TTL", "300")),
    }


@dataclass
class ClientConfig:
    """Configuration for a single client."""

    name: str
    providers: Dict[str, Dict[str, str]] = field(default_factory=dict)
    use: Dict[str, List[str]] = field(default_factory=dict)  # service -> providers

    def get_providers_for_service(self, service: str) -> List[str]:
        """Get providers to use for a service."""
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
        """Check if provider is configured."""
        return provider in self.providers

    def get_provider_credentials(self, provider: str) -> Dict[str, str]:
        """Get credentials for a provider."""
        if provider not in self.providers:
            raise ProviderNotConfiguredError(
                f"Provider '{provider}' not configured for client '{self.name}'"
            )
        return self.providers[provider]


class Config:
    """Main configuration handler."""

    def __init__(self, config_path: Optional[Path] = None):
        self.config_path = config_path or CONFIG_PATH
        self._data: Dict[str, Any] = {"clients": {}}
        self._load()

    def _load(self) -> None:
        """Load configuration from YAML file."""
        if self.config_path.exists():
            with open(self.config_path) as f:
                self._data = yaml.safe_load(f) or {"clients": {}}
            if "clients" not in self._data:
                self._data["clients"] = {}
            if "aliases" not in self._data:
                self._data["aliases"] = {}

    def _save(self) -> None:
        """Save configuration to YAML file."""
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.config_path, "w") as f:
            yaml.dump(self._data, f, default_flow_style=False, sort_keys=False)
        self.config_path.chmod(0o600)

    def exists(self) -> bool:
        """Check if config file exists."""
        return self.config_path.exists()

    def get_client(self, name: str) -> ClientConfig:
        """Get configuration for a specific client."""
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
        """List all configured clients."""
        return list(self._data.get("clients", {}).keys())

    def client_exists(self, name: str) -> bool:
        """Check if client exists."""
        return name in self._data.get("clients", {})

    def create_client(self, name: str) -> None:
        """Create a new client."""
        if "clients" not in self._data:
            self._data["clients"] = {}
        if name not in self._data["clients"]:
            self._data["clients"][name] = {"providers": {}, "use": {}}
            self._save()

    def delete_client(self, name: str) -> None:
        """Delete a client."""
        if name in self._data.get("clients", {}):
            del self._data["clients"][name]
            self._save()

    def add_provider(self, client: str, provider: str, credentials: Dict[str, str]) -> None:
        """Add a provider to a client."""
        if client not in self._data.get("clients", {}):
            raise ClientNotFoundError(f"Client '{client}' not found")

        self._data["clients"][client]["providers"][provider] = credentials
        self._save()

    def remove_provider(self, client: str, provider: str) -> None:
        """Remove a provider from a client."""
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
        """Set which providers to use for a service."""
        if client not in self._data.get("clients", {}):
            raise ClientNotFoundError(f"Client '{client}' not found")

        if "use" not in self._data["clients"][client]:
            self._data["clients"][client]["use"] = {}

        self._data["clients"][client]["use"][service] = providers
        self._save()

    def add_use(self, client: str, service: str, provider: str) -> None:
        """Add a provider to a service binding."""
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
        """Remove a service binding (or just one provider from it)."""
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
        """Get detailed info about a client."""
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
        """Resolve alias to real client name."""
        return self._data.get("aliases", {}).get(name, name)

    def set_alias(self, alias: str, client: str) -> None:
        """Create alias for client."""
        if client not in self._data.get("clients", {}):
            raise ClientNotFoundError(f"Client '{client}' not found")
        if "aliases" not in self._data:
            self._data["aliases"] = {}
        self._data["aliases"][alias] = client
        self._save()

    def remove_alias(self, alias: str) -> None:
        """Remove alias."""
        if alias in self._data.get("aliases", {}):
            del self._data["aliases"][alias]
            self._save()

    def list_aliases(self) -> Dict[str, str]:
        """List all aliases."""
        return self._data.get("aliases", {})
