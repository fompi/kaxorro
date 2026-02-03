"""Tests for service aggregation layer."""

import pytest
from unittest.mock import MagicMock, patch

from kaxorro.config import ClientConfig
from kaxorro.exceptions import ServiceNotAvailableError
from kaxorro.services import query_service


@pytest.fixture
def mock_client():
    """Create a mock client configuration."""
    return ClientConfig(
        name="test-client",
        providers={
            "cloudflare": {"api_token": "test_token"},
        },
        use={"domains": ["cloudflare"]},
    )


@pytest.fixture
def mock_provider():
    """Create a mock provider."""
    provider = MagicMock()
    provider.get_domains.return_value = [
        {"id": "1", "name": "example.com", "status": "active", "provider": "cloudflare"}
    ]
    provider.get_hosts.return_value = [
        {"id": "1", "type": "A", "name": "www", "content": "1.2.3.4", "provider": "cloudflare"}
    ]
    provider.get_vms.return_value = []
    provider.get_pcs.return_value = []
    return provider


class TestQueryService:
    """Tests for query_service function."""

    def test_query_domains(self, mock_client, mock_provider):
        with patch("kaxorro.services.create_provider", return_value=mock_provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = None
                results = query_service(mock_client, "domains", use_cache=False)

        assert len(results) == 1
        assert results[0]["name"] == "example.com"
        mock_provider.get_domains.assert_called_once()

    def test_query_hosts(self, mock_client, mock_provider):
        with patch("kaxorro.services.create_provider", return_value=mock_provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = None
                results = query_service(mock_client, "hosts", use_cache=False, domain="example.com")

        mock_provider.get_hosts.assert_called_once_with("example.com")

    def test_query_uses_cache(self, mock_client, mock_provider):
        cached_data = [{"id": "cached", "name": "cached.com"}]

        with patch("kaxorro.services.get_cache") as mock_cache:
            mock_cache.return_value.get.return_value = cached_data
            results = query_service(mock_client, "domains", use_cache=True)

        assert results == cached_data

    def test_query_refresh_ignores_cache(self, mock_client, mock_provider):
        cached_data = [{"id": "cached", "name": "cached.com"}]

        with patch("kaxorro.services.create_provider", return_value=mock_provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = cached_data
                results = query_service(mock_client, "domains", use_cache=True, refresh=True)

        # Should NOT return cached data when refresh=True
        assert results != cached_data

    def test_query_stores_in_cache(self, mock_client, mock_provider):
        with patch("kaxorro.services.create_provider", return_value=mock_provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = None
                query_service(mock_client, "domains", use_cache=True)

                # Should store results in cache
                mock_cache.return_value.set.assert_called_once()

    def test_query_no_providers_for_service(self):
        client = ClientConfig(
            name="test-client",
            providers={
                "cloudflare": {"api_token": "test"},
            },
            use={},  # No explicit bindings
        )

        # VMs are not supported by cloudflare
        with patch("kaxorro.services.get_cache") as mock_cache:
            mock_cache.return_value.get.return_value = None
            with pytest.raises(ServiceNotAvailableError):
                query_service(client, "vms", use_cache=False)

    def test_query_handles_not_implemented(self, mock_client):
        provider = MagicMock()
        provider.get_domains.side_effect = NotImplementedError("Not supported")

        with patch("kaxorro.services.create_provider", return_value=provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = None
                results = query_service(mock_client, "domains", use_cache=False)

        # Should return empty list, not raise
        assert results == []


class TestQueryServiceMultiProvider:
    """Tests for multi-provider queries."""

    def test_aggregates_results(self):
        client = ClientConfig(
            name="test-client",
            providers={
                "cloudflare": {"api_token": "test1"},
                "aws-route53": {"access_key_id": "ak", "secret_access_key": "sk", "region": "us-east-1"},
            },
            use={"domains": ["cloudflare", "aws-route53"]},
        )

        provider1 = MagicMock()
        provider1.get_domains.return_value = [{"name": "cf.com", "provider": "cloudflare"}]

        provider2 = MagicMock()
        provider2.get_domains.return_value = [{"name": "aws.com", "provider": "aws-route53"}]

        def create_mock_provider(provider_id, creds):
            if "cloudflare" in provider_id:
                return provider1
            return provider2

        with patch("kaxorro.services.create_provider", side_effect=create_mock_provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = None
                results = query_service(client, "domains", use_cache=False)

        assert len(results) == 2
        names = {r["name"] for r in results}
        assert names == {"cf.com", "aws.com"}

    def test_parallel_execution(self):
        """Test parallel execution with multiple providers."""
        client = ClientConfig(
            name="test-client",
            providers={
                "cloudflare": {"api_token": "test1"},
                "hetzner-dns": {"api_token": "test2"},
            },
            use={"domains": ["cloudflare", "hetzner-dns"]},
        )

        provider1 = MagicMock()
        provider1.get_domains.return_value = [{"name": "cf.com"}]

        provider2 = MagicMock()
        provider2.get_domains.return_value = [{"name": "hz.com"}]

        def create_mock_provider(provider_id, creds):
            if "cloudflare" in provider_id:
                return provider1
            return provider2

        with patch("kaxorro.services.create_provider", side_effect=create_mock_provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = None
                results = query_service(client, "domains", parallel=True, use_cache=False)

        assert len(results) == 2

    def test_parallel_execution_with_failure(self):
        """Test parallel execution handles individual provider failures."""
        client = ClientConfig(
            name="test-client",
            providers={
                "cloudflare": {"api_token": "test1"},
                "failing": {"api_token": "test2"},
            },
            use={"domains": ["cloudflare", "failing"]},
        )

        provider1 = MagicMock()
        provider1.get_domains.return_value = [{"name": "cf.com"}]

        def create_mock_provider(provider_id, creds):
            if "cloudflare" in provider_id:
                return provider1
            raise Exception("Provider connection failed")

        with patch("kaxorro.services.create_provider", side_effect=create_mock_provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = None
                # Should not raise, just log warning
                results = query_service(client, "domains", parallel=True, use_cache=False)

        # Only successful provider results
        assert len(results) == 1

    def test_query_vms(self):
        """Test querying VMs service."""
        client = ClientConfig(
            name="test-client",
            providers={
                "hetzner-cloud": {"token": "test"},
            },
            use={"vms": ["hetzner-cloud"]},
        )

        provider = MagicMock()
        provider.get_vms.return_value = [
            {"name": "web-server", "status": "running", "provider": "hetzner-cloud"}
        ]

        with patch("kaxorro.services.create_provider", return_value=provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = None
                results = query_service(client, "vms", use_cache=False)

        assert len(results) == 1
        assert results[0]["name"] == "web-server"

    def test_query_pcs(self):
        """Test querying PCs (dedicated servers) service."""
        client = ClientConfig(
            name="test-client",
            providers={
                "hetzner-robot": {"user": "test", "password": "pass"},
            },
            use={"pcs": ["hetzner-robot"]},
        )

        provider = MagicMock()
        provider.get_pcs.return_value = [
            {"name": "dedicated-1", "ip": "10.0.0.1", "provider": "hetzner-robot"}
        ]

        with patch("kaxorro.services.create_provider", return_value=provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = None
                results = query_service(client, "pcs", use_cache=False)

        assert len(results) == 1
        assert results[0]["name"] == "dedicated-1"

    def test_query_unknown_service(self):
        """Test querying unknown service returns empty list."""
        client = ClientConfig(
            name="test-client",
            providers={"cloudflare": {"api_token": "test"}},
            use={"unknown": ["cloudflare"]},
        )

        provider = MagicMock()

        with patch("kaxorro.services.create_provider", return_value=provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = None
                results = query_service(client, "unknown", use_cache=False)

        assert results == []

    def test_provider_not_in_client(self):
        """Test provider not in client raises ServiceNotAvailableError."""
        client = ClientConfig(
            name="test-client",
            providers={},  # No providers
            use={},
        )

        with patch("kaxorro.services.get_cache") as mock_cache:
            mock_cache.return_value.get.return_value = None
            # When no providers are configured, it should raise
            with pytest.raises(ServiceNotAvailableError):
                query_service(client, "domains", use_cache=False)

    def test_provider_raises_exception(self):
        """Test provider exception is logged and re-raised."""
        client = ClientConfig(
            name="test-client",
            providers={"cloudflare": {"api_token": "test"}},
            use={"domains": ["cloudflare"]},
        )

        provider = MagicMock()
        provider.get_domains.side_effect = Exception("API Error")

        with patch("kaxorro.services.create_provider", return_value=provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = None
                with pytest.raises(Exception) as exc_info:
                    query_service(client, "domains", use_cache=False)
                assert "API Error" in str(exc_info.value)
