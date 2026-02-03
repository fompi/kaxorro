"""Tests for Hetzner providers (Cloud and Robot)."""

import pytest
from unittest.mock import MagicMock, patch
import httpx

from kaxorro.providers.hetzner_cloud import HetznerCloudProvider
from kaxorro.providers.hetzner_robot import HetznerRobotProvider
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


# =============================================================================
# Hetzner Cloud Provider Tests
# =============================================================================

@pytest.fixture
def hcloud_provider():
    """Create Hetzner Cloud provider for testing."""
    return HetznerCloudProvider({"token": "test_token"}, test_mode=True)


class TestHetznerCloudProvider:
    """Tests for HetznerCloudProvider."""

    def test_test_connection_success(self, hcloud_provider):
        """Test successful connection test."""
        mock_resp = mock_response(200, {
            "servers": [],
            "meta": {"pagination": {}},
        })

        with patch.object(hcloud_provider._client, "request", return_value=mock_resp):
            with hcloud_provider:
                assert hcloud_provider.test_connection() is True

    def test_test_connection_failure(self, hcloud_provider):
        """Test failed connection test."""
        mock_resp = mock_response(401, {
            "error": {"message": "Invalid token"}
        })

        with patch.object(hcloud_provider._client, "request", return_value=mock_resp):
            with hcloud_provider:
                assert hcloud_provider.test_connection() is False

    def test_get_vms(self, hcloud_provider):
        """Test getting VMs."""
        mock_resp = mock_response(200, {
            "servers": [
                {
                    "id": 123,
                    "name": "web-server",
                    "status": "running",
                    "server_type": {"name": "cx11"},
                    "datacenter": {"name": "fsn1-dc14"},
                    "public_net": {
                        "ipv4": {"ip": "1.2.3.4"},
                        "ipv6": {"ip": "2001:db8::1"},
                    },
                    "image": {"name": "ubuntu-22.04"},
                },
                {
                    "id": 456,
                    "name": "db-server",
                    "status": "stopped",
                    "server_type": {"name": "cx21"},
                    "datacenter": {"name": "nbg1-dc3"},
                    "public_net": {
                        "ipv4": {"ip": "5.6.7.8"},
                        "ipv6": {"ip": "2001:db8::2"},
                    },
                    "image": None,
                },
            ],
            "meta": {"pagination": {}},
        })

        with patch.object(hcloud_provider._client, "request", return_value=mock_resp):
            with hcloud_provider:
                vms = hcloud_provider.get_vms()

        assert len(vms) == 2
        assert vms[0]["name"] == "web-server"
        assert vms[0]["status"] == "running"
        assert vms[0]["ip"] == "1.2.3.4"
        assert vms[0]["provider"] == "hetzner-cloud"
        assert vms[1]["name"] == "db-server"
        assert vms[1]["image"] == ""  # None image handled

    def test_get_vms_with_null_fields(self, hcloud_provider):
        """Test getting VMs when API returns null for nested fields."""
        mock_resp = mock_response(200, {
            "servers": [
                {
                    "id": 789,
                    "name": "minimal-server",
                    "status": "running",
                    "server_type": None,  # Can be null in some cases
                    "datacenter": None,
                    "public_net": None,
                    "image": None,
                },
                {
                    "id": 101,
                    "name": "partial-server",
                    "status": "stopped",
                    "server_type": {"name": "cx11"},
                    "datacenter": {"name": "fsn1"},
                    "public_net": {
                        "ipv4": None,  # ipv4 can be null if only ipv6
                        "ipv6": {"ip": "2001:db8::5"},
                    },
                    "image": {"name": "debian-12"},
                },
            ],
            "meta": {"pagination": {}},
        })

        with patch.object(hcloud_provider._client, "request", return_value=mock_resp):
            with hcloud_provider:
                vms = hcloud_provider.get_vms()

        assert len(vms) == 2
        # First VM with all null fields
        assert vms[0]["name"] == "minimal-server"
        assert vms[0]["type"] == ""
        assert vms[0]["datacenter"] == ""
        assert vms[0]["ip"] == ""
        assert vms[0]["ipv6"] == ""
        assert vms[0]["image"] == ""
        # Second VM with partial null fields
        assert vms[1]["name"] == "partial-server"
        assert vms[1]["ip"] == ""  # ipv4 is null
        assert vms[1]["ipv6"] == "2001:db8::5"

    def test_authentication_error(self, hcloud_provider):
        """Test authentication error handling."""
        mock_resp = mock_response(401, {
            "error": {"message": "Invalid token"}
        })

        with patch.object(hcloud_provider._client, "request", return_value=mock_resp):
            with hcloud_provider:
                with pytest.raises(AuthenticationError):
                    hcloud_provider.get_vms()

    def test_authorization_error(self, hcloud_provider):
        """Test 403 authorization error handling."""
        mock_resp = mock_response(403, {
            "error": {"message": "Forbidden"}
        })

        with patch.object(hcloud_provider._client, "request", return_value=mock_resp):
            with hcloud_provider:
                with pytest.raises(AuthenticationError) as exc_info:
                    hcloud_provider.get_vms()
            assert "permissions" in str(exc_info.value).lower()

    def test_api_error(self, hcloud_provider):
        """Test generic API error handling."""
        mock_resp = mock_response(500, {
            "error": {"message": "Internal server error"}
        })

        with patch.object(hcloud_provider._client, "request", return_value=mock_resp):
            with hcloud_provider:
                with pytest.raises(APIError):
                    hcloud_provider.get_vms()

    def test_timeout_error(self, hcloud_provider):
        """Test request timeout handling."""
        with patch.object(hcloud_provider._client, "request", side_effect=httpx.TimeoutException("Timeout")):
            with hcloud_provider:
                with pytest.raises(APIError) as exc_info:
                    hcloud_provider.get_vms()
            assert "timed out" in str(exc_info.value).lower()

    def test_request_error(self, hcloud_provider):
        """Test generic request error handling."""
        with patch.object(hcloud_provider._client, "request", side_effect=httpx.RequestError("Connection failed")):
            with hcloud_provider:
                with pytest.raises(APIError) as exc_info:
                    hcloud_provider.get_vms()
            assert "failed" in str(exc_info.value).lower()

    def test_pagination(self, hcloud_provider):
        """Test pagination handling."""
        page1_resp = mock_response(200, {
            "servers": [{"id": i, "name": f"server-{i}", "status": "running"} for i in range(50)],
            "meta": {"pagination": {"next_page": 2}},
        })

        page2_resp = mock_response(200, {
            "servers": [{"id": i, "name": f"server-{i}", "status": "running"} for i in range(50, 75)],
            "meta": {"pagination": {}},
        })

        call_count = [0]

        def mock_request(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return page1_resp
            return page2_resp

        with patch.object(hcloud_provider._client, "request", side_effect=mock_request):
            with hcloud_provider:
                vms = hcloud_provider.get_vms()

        assert len(vms) == 75

    def test_non_json_response(self, hcloud_provider):
        """Test handling of non-JSON response."""
        mock_resp = mock_response(500, text="Internal Server Error")

        with patch.object(hcloud_provider._client, "request", return_value=mock_resp):
            with hcloud_provider:
                with pytest.raises(APIError):
                    hcloud_provider.get_vms()

    def test_close(self, hcloud_provider):
        """Test closing the provider."""
        hcloud_provider.close()


# =============================================================================
# Hetzner Robot Provider Tests
# =============================================================================

@pytest.fixture
def hrobot_provider():
    """Create Hetzner Robot provider for testing."""
    return HetznerRobotProvider({"user": "testuser", "password": "testpass"}, test_mode=True)


class TestHetznerRobotProvider:
    """Tests for HetznerRobotProvider."""

    def test_test_connection_success(self, hrobot_provider):
        """Test successful connection test."""
        mock_resp = mock_response(200, [])

        with patch.object(hrobot_provider._client, "request", return_value=mock_resp):
            with hrobot_provider:
                assert hrobot_provider.test_connection() is True

    def test_test_connection_failure(self, hrobot_provider):
        """Test failed connection test."""
        mock_resp = mock_response(401, {
            "error": {"message": "Invalid credentials"}
        })

        with patch.object(hrobot_provider._client, "request", return_value=mock_resp):
            with hrobot_provider:
                assert hrobot_provider.test_connection() is False

    def test_get_pcs(self, hrobot_provider):
        """Test getting dedicated servers (PCs)."""
        mock_resp = mock_response(200, [
            {
                "server": {
                    "server_number": 12345,
                    "server_name": "dedicated-1",
                    "server_ip": "10.0.0.1",
                    "product": "PX121",
                    "dc": "FSN1-DC14",
                    "status": "ready",
                    "paid_until": "2025-12-31",
                }
            },
            {
                "server": {
                    "server_number": 67890,
                    "server_name": "dedicated-2",
                    "server_ip": "10.0.0.2",
                    "product": "EX101",
                    "dc": "NBG1-DC3",
                    "status": "ready",
                    "paid_until": "2025-06-30",
                }
            },
        ])

        with patch.object(hrobot_provider._client, "request", return_value=mock_resp):
            with hrobot_provider:
                pcs = hrobot_provider.get_pcs()

        assert len(pcs) == 2
        assert pcs[0]["name"] == "dedicated-1"
        assert pcs[0]["ip"] == "10.0.0.1"
        assert pcs[0]["product"] == "PX121"
        assert pcs[0]["provider"] == "hetzner-robot"
        assert pcs[1]["name"] == "dedicated-2"

    def test_authentication_error(self, hrobot_provider):
        """Test authentication error handling."""
        mock_resp = mock_response(401, {
            "error": {"message": "Invalid credentials"}
        })

        with patch.object(hrobot_provider._client, "request", return_value=mock_resp):
            with hrobot_provider:
                with pytest.raises(AuthenticationError):
                    hrobot_provider.get_pcs()

    def test_authorization_error(self, hrobot_provider):
        """Test 403 authorization error handling."""
        mock_resp = mock_response(403, {
            "error": {"message": "Forbidden"}
        })

        with patch.object(hrobot_provider._client, "request", return_value=mock_resp):
            with hrobot_provider:
                with pytest.raises(AuthenticationError) as exc_info:
                    hrobot_provider.get_pcs()
            assert "permissions" in str(exc_info.value).lower()

    def test_api_error(self, hrobot_provider):
        """Test generic API error handling."""
        mock_resp = mock_response(500, {
            "error": {"message": "Internal server error"}
        })

        with patch.object(hrobot_provider._client, "request", return_value=mock_resp):
            with hrobot_provider:
                with pytest.raises(APIError):
                    hrobot_provider.get_pcs()

    def test_timeout_error(self, hrobot_provider):
        """Test request timeout handling."""
        with patch.object(hrobot_provider._client, "request", side_effect=httpx.TimeoutException("Timeout")):
            with hrobot_provider:
                with pytest.raises(APIError) as exc_info:
                    hrobot_provider.get_pcs()
            assert "timed out" in str(exc_info.value).lower()

    def test_request_error(self, hrobot_provider):
        """Test generic request error handling."""
        with patch.object(hrobot_provider._client, "request", side_effect=httpx.RequestError("Connection failed")):
            with hrobot_provider:
                with pytest.raises(APIError) as exc_info:
                    hrobot_provider.get_pcs()
            assert "failed" in str(exc_info.value).lower()

    def test_non_json_response(self, hrobot_provider):
        """Test handling of non-JSON response."""
        mock_resp = mock_response(500, text="Internal Server Error")

        with patch.object(hrobot_provider._client, "request", return_value=mock_resp):
            with hrobot_provider:
                with pytest.raises(APIError):
                    hrobot_provider.get_pcs()

    def test_close(self, hrobot_provider):
        """Test closing the provider."""
        hrobot_provider.close()
