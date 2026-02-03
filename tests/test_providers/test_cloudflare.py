"""Tests for Cloudflare provider."""

import pytest
from unittest.mock import MagicMock, patch
import httpx

from kaxorro.providers.cloudflare import CloudflareProvider
from kaxorro.exceptions import AuthenticationError, APIError


def mock_response(status_code, json_data=None, text=None):
    """Create a mock httpx Response."""
    response = MagicMock(spec=httpx.Response)
    response.status_code = status_code
    if json_data is not None:
        response.json.return_value = json_data
    elif text is not None:
        response.json.side_effect = Exception("Not JSON")
        response.text = text
    return response


@pytest.fixture
def cf_provider():
    """Create Cloudflare provider for testing."""
    return CloudflareProvider({"api_token": "test_token"}, test_mode=True)


class TestCloudflareProvider:
    """Tests for CloudflareProvider."""

    def test_test_connection_success(self, cf_provider):
        """Test successful connection test."""
        mock_resp = mock_response(200, {
            "success": True,
            "result": [],
            "result_info": {"total_pages": 1},
        })

        with patch.object(cf_provider._client, "request", return_value=mock_resp):
            with cf_provider:
                assert cf_provider.test_connection() is True

    def test_test_connection_failure(self, cf_provider):
        """Test failed connection test."""
        mock_resp = mock_response(401, {
            "success": False,
            "errors": [{"message": "Invalid token"}],
        })

        with patch.object(cf_provider._client, "request", return_value=mock_resp):
            with cf_provider:
                assert cf_provider.test_connection() is False

    def test_get_domains(self, cf_provider):
        """Test getting domains."""
        mock_resp = mock_response(200, {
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

        with patch.object(cf_provider._client, "request", return_value=mock_resp):
            with cf_provider:
                domains = cf_provider.get_domains()

        assert len(domains) == 2
        assert domains[0]["name"] == "example.com"
        assert domains[0]["provider"] == "cloudflare"
        assert domains[1]["name"] == "test.com"

    def test_get_hosts(self, cf_provider):
        """Test getting DNS records."""
        # Create responses for zone lookup and DNS records
        zone_resp = mock_response(200, {
            "success": True,
            "result": [{"id": "zone_123", "name": "example.com"}],
            "result_info": {"total_pages": 1},
        })

        records_resp = mock_response(200, {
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

        def mock_request(method, path, **kwargs):
            if "dns_records" in path:
                return records_resp
            return zone_resp

        with patch.object(cf_provider._client, "request", side_effect=mock_request):
            with cf_provider:
                records = cf_provider.get_hosts("example.com")

        assert len(records) == 2
        assert records[0]["type"] == "A"
        assert records[0]["content"] == "1.2.3.4"
        assert records[1]["type"] == "CNAME"

    def test_get_hosts_zone_not_found(self, cf_provider):
        """Test getting hosts for non-existent zone."""
        mock_resp = mock_response(200, {
            "success": True,
            "result": [],
            "result_info": {"total_pages": 1},
        })

        with patch.object(cf_provider._client, "request", return_value=mock_resp):
            with cf_provider:
                with pytest.raises(APIError) as exc_info:
                    cf_provider.get_hosts("nonexistent.com")

        assert "not found" in str(exc_info.value).lower()

    def test_authentication_error(self, cf_provider):
        """Test authentication error handling."""
        mock_resp = mock_response(401, {
            "success": False,
            "errors": [{"message": "Invalid token"}],
        })

        with patch.object(cf_provider._client, "request", return_value=mock_resp):
            with cf_provider:
                with pytest.raises(AuthenticationError):
                    cf_provider.get_domains()

    def test_authorization_error(self, cf_provider):
        """Test 403 authorization error handling."""
        mock_resp = mock_response(403, {
            "success": False,
            "errors": [{"message": "Forbidden"}],
        })

        with patch.object(cf_provider._client, "request", return_value=mock_resp):
            with cf_provider:
                with pytest.raises(AuthenticationError) as exc_info:
                    cf_provider.get_domains()
            assert "permissions" in str(exc_info.value).lower()

    def test_api_error(self, cf_provider):
        """Test generic API error handling."""
        mock_resp = mock_response(200, {
            "success": False,
            "errors": [{"message": "Rate limit exceeded"}],
        })

        with patch.object(cf_provider._client, "request", return_value=mock_resp):
            with cf_provider:
                with pytest.raises(APIError) as exc_info:
                    cf_provider.get_domains()
            assert "rate limit" in str(exc_info.value).lower()

    def test_timeout_error(self, cf_provider):
        """Test request timeout handling."""
        with patch.object(cf_provider._client, "request", side_effect=httpx.TimeoutException("Timeout")):
            with cf_provider:
                with pytest.raises(APIError) as exc_info:
                    cf_provider.get_domains()
            assert "timed out" in str(exc_info.value).lower()

    def test_request_error(self, cf_provider):
        """Test generic request error handling."""
        with patch.object(cf_provider._client, "request", side_effect=httpx.RequestError("Connection failed")):
            with cf_provider:
                with pytest.raises(APIError) as exc_info:
                    cf_provider.get_domains()
            assert "failed" in str(exc_info.value).lower()

    def test_pagination(self, cf_provider):
        """Test pagination handling."""
        page1_resp = mock_response(200, {
            "success": True,
            "result": [{"id": f"zone_{i}", "name": f"domain{i}.com", "status": "active"} for i in range(50)],
            "result_info": {"total_pages": 2},
        })

        page2_resp = mock_response(200, {
            "success": True,
            "result": [{"id": f"zone_{i}", "name": f"domain{i}.com", "status": "active"} for i in range(50, 75)],
            "result_info": {"total_pages": 2},
        })

        call_count = [0]

        def mock_request(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return page1_resp
            return page2_resp

        with patch.object(cf_provider._client, "request", side_effect=mock_request):
            with cf_provider:
                domains = cf_provider.get_domains()

        assert len(domains) == 75

    def test_get_hosts_all_domains(self, cf_provider):
        """Test getting hosts from all domains."""
        zones_resp = mock_response(200, {
            "success": True,
            "result": [
                {"id": "zone_1", "name": "example.com"},
                {"id": "zone_2", "name": "test.com"},
            ],
            "result_info": {"total_pages": 1},
        })

        records1_resp = mock_response(200, {
            "success": True,
            "result": [
                {"id": "rec_1", "type": "A", "name": "example.com", "content": "1.1.1.1", "ttl": 300},
            ],
            "result_info": {"total_pages": 1},
        })

        records2_resp = mock_response(200, {
            "success": True,
            "result": [
                {"id": "rec_2", "type": "A", "name": "test.com", "content": "2.2.2.2", "ttl": 300},
            ],
            "result_info": {"total_pages": 1},
        })

        call_count = [0]

        def mock_request(method, path, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return zones_resp
            elif "zone_1" in path:
                return records1_resp
            else:
                return records2_resp

        with patch.object(cf_provider._client, "request", side_effect=mock_request):
            with cf_provider:
                records = cf_provider.get_hosts()

        assert len(records) == 2
        contents = [r["content"] for r in records]
        assert "1.1.1.1" in contents
        assert "2.2.2.2" in contents

    def test_non_json_response(self, cf_provider):
        """Test handling of non-JSON response."""
        mock_resp = mock_response(500, text="Internal Server Error")

        with patch.object(cf_provider._client, "request", return_value=mock_resp):
            with cf_provider:
                with pytest.raises(APIError):
                    cf_provider.get_domains()

    def test_close(self, cf_provider):
        """Test closing the provider."""
        cf_provider.close()
        # Should not raise even when client is closed
