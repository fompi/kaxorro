"""Hetzner Cloud provider implementation."""

from typing import Any, Dict, List

import httpx

from ..debug import debug_request, debug_response
from ..exceptions import APIError, AuthenticationError
from .base import BaseProvider

BASE_URL = "https://api.hetzner.cloud/v1"


class HetznerCloudProvider(BaseProvider):
    """Hetzner Cloud API provider."""

    PROVIDER_ID = "hetzner-cloud"
    PROVIDER_NAME = "Hetzner Cloud"

    def __init__(self, credentials: Dict[str, str], test_mode: bool = False):
        super().__init__(credentials, test_mode)
        self._client = httpx.Client(
            base_url=BASE_URL,
            headers={
                "Authorization": f"Bearer {credentials.get('token', '')}",
                "Content-Type": "application/json",
            },
            timeout=self._timeout,
        )

    def _request(self, method: str, path: str, **kwargs) -> Dict[str, Any]:
        """Make API request and handle errors."""
        url = f"{BASE_URL}{path}"
        debug_request(method, url, dict(self._client.headers))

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
                "Hetzner Cloud authentication failed. Check your API token."
            )

        if response.status_code == 403:
            raise AuthenticationError(
                "Hetzner Cloud authorization failed. Token may lack required permissions."
            )

        if response.status_code >= 400:
            error = data.get("error", {}) if isinstance(data, dict) else {}
            msg = error.get("message", str(data))
            raise APIError(f"Hetzner Cloud API error: {msg}", status_code=response.status_code)

        return data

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

    def test_connection(self) -> bool:
        """Test if credentials are valid."""
        try:
            self._request("GET", "/servers", params={"per_page": 1})
            return True
        except (AuthenticationError, APIError):
            return False

    def _format_traffic(self, bytes_val: int | None) -> str:
        """Format traffic bytes to human-readable string."""
        if not bytes_val:
            return ""
        gb = bytes_val / (1024 ** 3)
        if gb >= 1000:
            return f"{gb / 1024:.1f}TB"
        return f"{gb:.1f}GB"

    def get_vms(self) -> List[Dict[str, Any]]:
        """Get list of cloud servers (VMs)."""
        servers = self._paginate("/servers", "servers")

        results = []
        for s in servers:
            server_type = s.get("server_type") or {}
            datacenter = s.get("datacenter") or {}
            public_net = s.get("public_net") or {}
            image = s.get("image") or {}
            labels = s.get("labels") or {}
            protection = s.get("protection") or {}

            # Extract specs
            cpus = server_type.get("cores", 0)
            memory_gb = server_type.get("memory", 0)
            disk_gb = s.get("primary_disk_size") or server_type.get("disk", 0)

            results.append({
                "id": s["id"],
                "name": s["name"],
                "status": s["status"],
                "type": server_type.get("name", ""),
                "cpus": cpus,
                "memory": memory_gb,
                "disk": disk_gb,
                "datacenter": datacenter.get("name", ""),
                "location": datacenter.get("location", {}).get("city", ""),
                "ip": (public_net.get("ipv4") or {}).get("ip", ""),
                "ipv6": (public_net.get("ipv6") or {}).get("ip", ""),
                "image": image.get("name", ""),
                "labels": labels,
                "created": s.get("created", "")[:10] if s.get("created") else "",
                "rescue": s.get("rescue_enabled", False),
                "locked": s.get("locked", False),
                "protected": protection.get("delete", False),
                "backup_window": s.get("backup_window") or "",
                "volumes": len(s.get("volumes") or []),
                "load_balancers": len(s.get("load_balancers") or []),
                "traffic_out": self._format_traffic(s.get("outgoing_traffic")),
                "traffic_in": self._format_traffic(s.get("ingoing_traffic")),
                "provider": self.PROVIDER_ID,
            })

        return results

    def close(self) -> None:
        """Close the HTTP client."""
        self._client.close()
