"""Hetzner Robot provider implementation."""

from typing import Any, Dict, List

import httpx

from ..debug import debug_request, debug_response
from ..exceptions import APIError, AuthenticationError
from .base import BaseProvider

BASE_URL = "https://robot-ws.your-server.de"


class HetznerRobotProvider(BaseProvider):
    """Hetzner Robot API provider (dedicated servers)."""

    PROVIDER_ID = "hetzner-robot"
    PROVIDER_NAME = "Hetzner Robot"

    def __init__(self, credentials: Dict[str, str], test_mode: bool = False):
        super().__init__(credentials, test_mode)
        self._client = httpx.Client(
            base_url=BASE_URL,
            auth=(credentials.get("user", ""), credentials.get("password", "")),
            timeout=self._timeout,
        )

    def _request(self, method: str, path: str, **kwargs) -> Any:
        """Make API request and handle errors."""
        url = f"{BASE_URL}{path}"
        # Don't log auth header for basic auth (it's in the request itself)
        debug_request(method, url)

        try:
            response = self._client.request(method, path, **kwargs)
        except httpx.TimeoutException:
            raise APIError(f"Request timed out after {self._timeout}s")
        except httpx.RequestError as e:
            raise APIError(f"Request failed: {e}")

        try:
            data = response.json()
        except Exception:
            data = {"raw": response.text}

        debug_response(response.status_code, data)

        if response.status_code == 401:
            raise AuthenticationError(
                "Hetzner Robot authentication failed. Check your user and password."
            )

        if response.status_code == 403:
            raise AuthenticationError(
                "Hetzner Robot authorization failed. Credentials may lack required permissions."
            )

        if response.status_code >= 400:
            error = data.get("error", {}) if isinstance(data, dict) else {}
            msg = error.get("message", str(data))
            raise APIError(f"Hetzner Robot API error: {msg}", status_code=response.status_code)

        return data

    def test_connection(self) -> bool:
        """Test if credentials are valid."""
        try:
            self._request("GET", "/server")
            return True
        except (AuthenticationError, APIError):
            return False

    def get_pcs(self) -> List[Dict[str, Any]]:
        """Get list of dedicated servers."""
        data = self._request("GET", "/server")

        # Robot API returns list of {"server": {...}} objects
        servers = [item.get("server", item) for item in data]

        return [
            {
                "id": s.get("server_number", ""),
                "name": s.get("server_name", ""),
                "ip": s.get("server_ip", ""),
                "product": s.get("product", ""),
                "datacenter": s.get("dc", ""),
                "status": s.get("status", ""),
                "paid_until": s.get("paid_until", ""),
                "provider": self.PROVIDER_ID,
            }
            for s in servers
        ]

    def close(self) -> None:
        """Close the HTTP client."""
        self._client.close()
