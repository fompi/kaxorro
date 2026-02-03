"""Tests for Cloudflare provider."""

import pytest

# Skip tests if respx not available
respx = pytest.importorskip("respx")
from httpx import Response

from kaxorro.providers.cloudflare import CloudflareProvider
from kaxorro.exceptions import AuthenticationError, APIError


@pytest.fixture
def cf_provider():
    """Create Cloudflare provider for testing."""
    return CloudflareProvider({"api_token": "test_token"}, test_mode=True)


class TestCloudflareProvider:
    """Tests for CloudflareProvider."""

    @respx.mock
    def test_test_connection_success(self, cf_provider):
        """Test successful connection test."""
        respx.get("https://api.cloudflare.com/client/v4/zones").mock(
            return_value=Response(200, json={
                "success": True,
                "result": [],
                "result_info": {"total_pages": 1},
            })
        )

        with cf_provider:
            assert cf_provider.test_connection() is True

    @respx.mock
    def test_test_connection_failure(self, cf_provider):
        """Test failed connection test."""
        respx.get("https://api.cloudflare.com/client/v4/zones").mock(
            return_value=Response(401, json={
                "success": False,
                "errors": [{"message": "Invalid token"}],
            })
        )

        with cf_provider:
            assert cf_provider.test_connection() is False

    @respx.mock
    def test_get_domains(self, cf_provider):
        """Test getting domains."""
        respx.get("https://api.cloudflare.com/client/v4/zones").mock(
            return_value=Response(200, json={
                "success": True,
                "result": [
                    {
                        "id": "zone_123",
                        "name": "example.com",
                        "status": "active",
                        "paused": False,
                        "name_servers": ["ns1.cloudflare.com", "ns2.cloudflare.com"],
                        "created_on": "2024-01-01T00:00:00Z",
                    },
                    {
                        "id": "zone_456",
                        "name": "test.com",
                        "status": "active",
                        "paused": False,
                        "name_servers": ["ns1.cloudflare.com", "ns2.cloudflare.com"],
                        "created_on": "2024-01-02T00:00:00Z",
                    },
                ],
                "result_info": {"total_pages": 1},
            })
        )

        with cf_provider:
            domains = cf_provider.get_domains()

        assert len(domains) == 2
        assert domains[0]["name"] == "example.com"
        assert domains[0]["provider"] == "cloudflare"
        assert domains[1]["name"] == "test.com"

    @respx.mock
    def test_get_hosts(self, cf_provider):
        """Test getting DNS records."""
        # Mock zone lookup
        respx.get("https://api.cloudflare.com/client/v4/zones").mock(
            return_value=Response(200, json={
                "success": True,
                "result": [{"id": "zone_123", "name": "example.com"}],
                "result_info": {"total_pages": 1},
            })
        )

        # Mock DNS records
        respx.get("https://api.cloudflare.com/client/v4/zones/zone_123/dns_records").mock(
            return_value=Response(200, json={
                "success": True,
                "result": [
                    {
                        "id": "rec_1",
                        "type": "A",
                        "name": "example.com",
                        "content": "1.2.3.4",
                        "ttl": 300,
                        "proxied": True,
                    },
                    {
                        "id": "rec_2",
                        "type": "CNAME",
                        "name": "www.example.com",
                        "content": "example.com",
                        "ttl": 3600,
                        "proxied": False,
                    },
                ],
                "result_info": {"total_pages": 1},
            })
        )

        with cf_provider:
            records = cf_provider.get_hosts("example.com")

        assert len(records) == 2
        assert records[0]["type"] == "A"
        assert records[0]["content"] == "1.2.3.4"
        assert records[1]["type"] == "CNAME"

    @respx.mock
    def test_get_hosts_zone_not_found(self, cf_provider):
        """Test getting hosts for non-existent zone."""
        respx.get("https://api.cloudflare.com/client/v4/zones").mock(
            return_value=Response(200, json={
                "success": True,
                "result": [],
                "result_info": {"total_pages": 1},
            })
        )

        with cf_provider:
            with pytest.raises(APIError) as exc_info:
                cf_provider.get_hosts("nonexistent.com")

        assert "not found" in str(exc_info.value).lower()

    @respx.mock
    def test_authentication_error(self, cf_provider):
        """Test authentication error handling."""
        respx.get("https://api.cloudflare.com/client/v4/zones").mock(
            return_value=Response(401, json={
                "success": False,
                "errors": [{"message": "Invalid token"}],
            })
        )

        with cf_provider:
            with pytest.raises(AuthenticationError):
                cf_provider.get_domains()
