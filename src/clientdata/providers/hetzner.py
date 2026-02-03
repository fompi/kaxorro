"""Hetzner API provider (Cloud and Robot)."""

from typing import Any, Dict, List, Optional

import httpx

from ..config import HetznerConfig
from ..exceptions import APIError, AuthenticationError, ProviderNotConfiguredError

CLOUD_BASE_URL = "https://api.hetzner.cloud/v1"
ROBOT_BASE_URL = "https://robot-ws.your-server.de"

# Columns for output - default (most useful) and all available
VM_COLUMNS_DEFAULT = ["name", "status", "server_type", "ipv4", "datacenter"]
VM_COLUMNS_ALL = [
    "id",
    "name",
    "status",
    "server_type",
    "datacenter",
    "ipv4",
    "ipv6",
    "image",
]
VM_SIMPLE_FIELD = "name"

SERVER_COLUMNS_DEFAULT = ["server_name", "server_ip", "product", "dc", "status"]
SERVER_COLUMNS_ALL = [
    "server_number",
    "server_name",
    "server_ip",
    "product",
    "dc",
    "status",
    "paid_until",
]
SERVER_SIMPLE_FIELD = "server_ip"


class HetznerCloudClient:
    """Client for Hetzner Cloud API (VMs)."""

    def __init__(self, config: HetznerConfig):
        if not config.has_cloud:
            raise ProviderNotConfiguredError(
                "Hetzner Cloud token not configured. "
                "Set 'cloud_token' in hetzner config."
            )

        self.config = config
        self._client = httpx.Client(
            base_url=CLOUD_BASE_URL,
            headers={
                "Authorization": f"Bearer {config.cloud_token}",
                "Content-Type": "application/json",
            },
            timeout=30.0,
        )

    def _request(self, method: str, path: str, **kwargs) -> Dict[str, Any]:
        """Make API request and handle errors."""
        try:
            response = self._client.request(method, path, **kwargs)
        except httpx.RequestError as e:
            raise APIError(f"Request failed: {e}")

        if response.status_code == 401:
            raise AuthenticationError(
                "Hetzner Cloud authentication failed. Check your API token."
            )

        if response.status_code == 403:
            raise AuthenticationError(
                "Hetzner Cloud authorization failed. "
                "Token may lack required permissions."
            )

        if response.status_code >= 400:
            try:
                data = response.json()
                error = data.get("error", {})
                msg = error.get("message", response.text)
            except Exception:
                msg = response.text
            raise APIError(
                f"Hetzner Cloud API error: {msg}",
                status_code=response.status_code,
            )

        return response.json()

    def _paginate(self, path: str, key: str) -> List[Dict]:
        """Fetch all pages of results."""
        params: Dict[str, Any] = {"per_page": 50, "page": 1}
        all_results: List[Dict] = []

        while True:
            data = self._request("GET", path, params=params)
            all_results.extend(data.get(key, []))

            meta = data.get("meta", {}).get("pagination", {})
            next_page = meta.get("next_page")

            if not next_page:
                break

            params["page"] = next_page

        return all_results

    def list_servers(self) -> List[Dict[str, Any]]:
        """List all cloud servers (VMs)."""
        servers = self._paginate("/servers", "servers")

        # Normalize output
        return [
            {
                "id": s["id"],
                "name": s["name"],
                "status": s["status"],
                "server_type": s.get("server_type", {}).get("name", ""),
                "datacenter": s.get("datacenter", {}).get("name", ""),
                "ipv4": s.get("public_net", {}).get("ipv4", {}).get("ip", ""),
                "ipv6": s.get("public_net", {}).get("ipv6", {}).get("ip", ""),
                "image": s.get("image", {}).get("name", "") if s.get("image") else "",
            }
            for s in servers
        ]

    def close(self) -> None:
        """Close the HTTP client."""
        self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class HetznerRobotClient:
    """Client for Hetzner Robot API (dedicated servers)."""

    def __init__(self, config: HetznerConfig):
        if not config.has_robot:
            raise ProviderNotConfiguredError(
                "Hetzner Robot credentials not configured. "
                "Set 'robot_user' and 'robot_password' in hetzner config."
            )

        self.config = config
        self._client = httpx.Client(
            base_url=ROBOT_BASE_URL,
            auth=(config.robot_user, config.robot_password),
            timeout=30.0,
        )

    def _request(self, method: str, path: str, **kwargs) -> Any:
        """Make API request and handle errors."""
        try:
            response = self._client.request(method, path, **kwargs)
        except httpx.RequestError as e:
            raise APIError(f"Request failed: {e}")

        if response.status_code == 401:
            raise AuthenticationError(
                "Hetzner Robot authentication failed. "
                "Check your robot_user and robot_password."
            )

        if response.status_code == 403:
            raise AuthenticationError(
                "Hetzner Robot authorization failed. "
                "Credentials may lack required permissions."
            )

        if response.status_code >= 400:
            try:
                data = response.json()
                error = data.get("error", {})
                msg = error.get("message", response.text)
            except Exception:
                msg = response.text
            raise APIError(
                f"Hetzner Robot API error: {msg}",
                status_code=response.status_code,
            )

        return response.json()

    def list_servers(self) -> List[Dict[str, Any]]:
        """List all dedicated servers."""
        data = self._request("GET", "/server")

        # Robot API returns list of {"server": {...}} objects
        servers = [item.get("server", item) for item in data]

        # Normalize output
        return [
            {
                "server_number": s.get("server_number", ""),
                "server_name": s.get("server_name", ""),
                "server_ip": s.get("server_ip", ""),
                "product": s.get("product", ""),
                "dc": s.get("dc", ""),
                "status": s.get("status", ""),
                "paid_until": s.get("paid_until", ""),
            }
            for s in servers
        ]

    def close(self) -> None:
        """Close the HTTP client."""
        self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
