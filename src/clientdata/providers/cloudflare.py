"""Cloudflare API provider."""

from typing import Any, Dict, List, Optional

import httpx

from ..config import CloudflareConfig
from ..exceptions import APIError, AuthenticationError

BASE_URL = "https://api.cloudflare.com/client/v4"

# Columns for output - default (most useful) and all available
ZONE_COLUMNS_DEFAULT = ["name", "status", "paused"]
ZONE_COLUMNS_ALL = ["id", "name", "status", "paused", "name_servers", "created_on"]
ZONE_SIMPLE_FIELD = "name"

RECORD_COLUMNS_DEFAULT = ["type", "name", "content", "ttl", "proxied"]
RECORD_COLUMNS_ALL = ["id", "type", "name", "content", "ttl", "proxied", "comment"]
RECORD_SIMPLE_FIELD = "name"


class CloudflareClient:
    """Client for Cloudflare API."""

    def __init__(self, config: CloudflareConfig):
        self.config = config
        self._client = httpx.Client(
            base_url=BASE_URL,
            headers={
                "Authorization": f"Bearer {config.api_token}",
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
                "Cloudflare authentication failed. Check your API token."
            )

        if response.status_code == 403:
            raise AuthenticationError(
                "Cloudflare authorization failed. "
                "Token may lack required permissions."
            )

        data = response.json()

        if not data.get("success", False):
            errors = data.get("errors", [])
            error_msg = "; ".join(e.get("message", str(e)) for e in errors)
            raise APIError(
                f"Cloudflare API error: {error_msg}",
                status_code=response.status_code,
            )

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

    def list_zones(self) -> List[Dict[str, Any]]:
        """List all DNS zones."""
        zones = self._paginate("/zones")

        # Normalize output
        return [
            {
                "id": z["id"],
                "name": z["name"],
                "status": z["status"],
                "paused": z.get("paused", False),
                "name_servers": z.get("name_servers", []),
                "created_on": z.get("created_on", ""),
            }
            for z in zones
        ]

    def get_zone_id(self, zone_name: str) -> Optional[str]:
        """Get zone ID by name."""
        data = self._request("GET", "/zones", params={"name": zone_name})
        results = data.get("result", [])
        if results:
            return results[0]["id"]
        return None

    def list_dns_records(
        self,
        zone_name: str,
        record_types: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """List DNS records for a zone."""
        zone_id = self.get_zone_id(zone_name)
        if not zone_id:
            raise APIError(f"Zone '{zone_name}' not found")

        # If specific types requested, fetch each separately
        if record_types:
            all_records = []
            for rtype in record_types:
                records = self._paginate(
                    f"/zones/{zone_id}/dns_records",
                    params={"type": rtype.upper()},
                )
                all_records.extend(records)
        else:
            all_records = self._paginate(f"/zones/{zone_id}/dns_records")

        # Normalize output
        return [
            {
                "id": r["id"],
                "type": r["type"],
                "name": r["name"],
                "content": r["content"],
                "ttl": r.get("ttl", 1),
                "proxied": r.get("proxied", False),
                "comment": r.get("comment", ""),
            }
            for r in all_records
        ]

    def close(self) -> None:
        """Close the HTTP client."""
        self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
