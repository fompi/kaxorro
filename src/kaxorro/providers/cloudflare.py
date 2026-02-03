"""Cloudflare provider implementation."""

from typing import Any, Dict, List, Optional

import httpx

from ..debug import debug_request, debug_response
from ..exceptions import APIError, AuthenticationError
from .base import BaseProvider

BASE_URL = "https://api.cloudflare.com/client/v4"


class CloudflareProvider(BaseProvider):
    """Cloudflare API provider."""

    PROVIDER_ID = "cloudflare"
    PROVIDER_NAME = "Cloudflare"

    def __init__(self, credentials: Dict[str, str], test_mode: bool = False):
        super().__init__(credentials, test_mode)
        self._client = httpx.Client(
            base_url=BASE_URL,
            headers={
                "Authorization": f"Bearer {credentials.get('api_token', '')}",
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
                "Cloudflare authentication failed. Check your API token."
            )

        if response.status_code == 403:
            raise AuthenticationError(
                "Cloudflare authorization failed. Token may lack required permissions."
            )

        if not data.get("success", False):
            errors = data.get("errors", [])
            error_msg = "; ".join(e.get("message", str(e)) for e in errors)
            raise APIError(f"Cloudflare API error: {error_msg}", status_code=response.status_code)

        return data

    def _paginate(self, path: str, params: Optional[Dict] = None) -> List[Dict]:
        """Fetch all pages of results."""
        params = params or {}
        params["per_page"] = 50
        params["page"] = 1

        all_results = []

        while True:
            data = self._request("GET", path, params=params)
            all_results.extend(data.get("result", []))

            result_info = data.get("result_info", {})
            total_pages = result_info.get("total_pages", 1)

            if params["page"] >= total_pages:
                break

            params["page"] += 1

        return all_results

    def test_connection(self) -> bool:
        """Test if credentials are valid."""
        try:
            self._request("GET", "/zones", params={"per_page": 1})
            return True
        except (AuthenticationError, APIError):
            return False

    def get_domains(self) -> List[Dict[str, Any]]:
        """Get list of DNS zones."""
        zones = self._paginate("/zones")

        return [
            {
                "id": z["id"],
                "name": z["name"],
                "status": z["status"],
                "paused": z.get("paused", False),
                "name_servers": z.get("name_servers", []),
                "created_on": z.get("created_on", ""),
                "provider": self.PROVIDER_ID,
            }
            for z in zones
        ]

    def _get_zone_id(self, zone_name: str) -> Optional[str]:
        """Get zone ID by name."""
        data = self._request("GET", "/zones", params={"name": zone_name})
        results = data.get("result", [])
        if results:
            return results[0]["id"]
        return None

    def get_hosts(self, domain: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get DNS records."""
        if domain:
            # Single domain
            zone_id = self._get_zone_id(domain)
            if not zone_id:
                raise APIError(f"Zone '{domain}' not found")
            zones = [(zone_id, domain)]
        else:
            # All domains
            all_zones = self._paginate("/zones")
            zones = [(z["id"], z["name"]) for z in all_zones]

        all_records = []
        for zone_id, zone_name in zones:
            records = self._paginate(f"/zones/{zone_id}/dns_records")
            for r in records:
                all_records.append({
                    "id": r["id"],
                    "type": r["type"],
                    "name": r["name"],
                    "content": r["content"],
                    "ttl": r.get("ttl", 1),
                    "proxied": r.get("proxied", False),
                    "comment": r.get("comment", ""),
                    "provider": self.PROVIDER_ID,
                })

        return all_records

    def close(self) -> None:
        """Close the HTTP client."""
        self._client.close()
