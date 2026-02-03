"""Configuration management for clientdata."""

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

import yaml

from .exceptions import (
    ClientNotFoundError,
    ConfigNotFoundError,
    ProviderNotConfiguredError,
)

CONFIG_PATH = Path.home() / ".clientdata.yaml"


@dataclass
class CloudflareConfig:
    """Cloudflare provider configuration."""

    api_token: str


@dataclass
class HetznerConfig:
    """Hetzner provider configuration."""

    cloud_token: Optional[str] = None
    robot_user: Optional[str] = None
    robot_password: Optional[str] = None

    @property
    def has_cloud(self) -> bool:
        return self.cloud_token is not None

    @property
    def has_robot(self) -> bool:
        return self.robot_user is not None and self.robot_password is not None


@dataclass
class ClientConfig:
    """Configuration for a single client."""

    name: str
    cloudflare: Optional[CloudflareConfig] = None
    hetzner: Optional[HetznerConfig] = None


class Config:
    """Main configuration handler."""

    def __init__(self, config_path: Optional[Path] = None):
        self.config_path = config_path or CONFIG_PATH
        self._data: Dict = {}
        self._load()

    def _load(self) -> None:
        """Load configuration from YAML file."""
        if not self.config_path.exists():
            raise ConfigNotFoundError(
                f"Configuration file not found: {self.config_path}\n"
                f"Create it with your client credentials. Example:\n\n"
                f"clients:\n"
                f"  myclient:\n"
                f"    cloudflare:\n"
                f"      api_token: your_token_here\n"
                f"    hetzner:\n"
                f"      cloud_token: your_hcloud_token\n"
                f"      robot_user: your_robot_user\n"
                f"      robot_password: your_robot_pass\n"
            )

        with open(self.config_path) as f:
            self._data = yaml.safe_load(f) or {}

        if "clients" not in self._data:
            raise ConfigNotFoundError(
                "Configuration file must have a 'clients' section"
            )

    def get_client(self, name: str) -> ClientConfig:
        """Get configuration for a specific client."""
        clients = self._data.get("clients", {})

        if name not in clients:
            available = ", ".join(clients.keys()) if clients else "none"
            raise ClientNotFoundError(
                f"Client '{name}' not found in configuration. "
                f"Available clients: {available}"
            )

        client_data = clients[name]

        # Parse Cloudflare config
        cloudflare = None
        cf_data = client_data.get("cloudflare")
        if cf_data:
            cloudflare = CloudflareConfig(
                api_token=cf_data.get("api_token", "")
            )

        # Parse Hetzner config
        hetzner = None
        hz_data = client_data.get("hetzner")
        if hz_data:
            hetzner = HetznerConfig(
                cloud_token=hz_data.get("cloud_token"),
                robot_user=hz_data.get("robot_user"),
                robot_password=hz_data.get("robot_password"),
            )

        return ClientConfig(
            name=name,
            cloudflare=cloudflare,
            hetzner=hetzner,
        )

    def list_clients(self) -> List[str]:
        """List all configured clients."""
        return list(self._data.get("clients", {}).keys())


def get_cloudflare_config(client: ClientConfig) -> CloudflareConfig:
    """Get Cloudflare config or raise if not configured."""
    if not client.cloudflare:
        raise ProviderNotConfiguredError(
            f"Cloudflare not configured for client '{client.name}'"
        )
    if not client.cloudflare.api_token:
        raise ProviderNotConfiguredError(
            f"Cloudflare api_token not set for client '{client.name}'"
        )
    return client.cloudflare


def get_hetzner_config(client: ClientConfig) -> HetznerConfig:
    """Get Hetzner config or raise if not configured."""
    if not client.hetzner:
        raise ProviderNotConfiguredError(
            f"Hetzner not configured for client '{client.name}'"
        )
    return client.hetzner
