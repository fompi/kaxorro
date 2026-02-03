"""Tests for async service layer."""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock

from kaxorro.config import ClientConfig
from kaxorro.exceptions import ServiceNotAvailableError
from kaxorro.services import (
    query_service,
    query_service_async,
    _query_parallel,
    _query_sequential,
    _query_single_provider,
)


@pytest.fixture
def mock_client():
    """Create a mock client configuration."""
    return ClientConfig(
        name="test-client",
        providers={
            "cloudflare": {"api_token": "test_token"},
            "aws-route53": {"access_key_id": "ak", "secret_access_key": "sk", "region": "us-east-1"},
        },
        use={"domains": ["cloudflare", "aws-route53"]},
    )


@pytest.fixture
def mock_provider():
    """Create a mock provider."""
    provider = MagicMock()
    provider.get_domains.return_value = [
        {"id": "1", "name": "example.com", "status": "active", "provider": "cloudflare"}
    ]
    return provider


class TestQueryServiceParallel:
    """Tests for parallel query execution."""

    def test_parallel_multiple_providers(self, mock_client, mock_provider):
        with patch("kaxorro.services.create_provider", return_value=mock_provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = None
                results = query_service(
                    mock_client, "domains", use_cache=False, parallel=True, max_workers=2
                )

        # Should have results from both providers
        assert len(results) == 2  # 1 from each provider

    def test_parallel_handles_exceptions(self, mock_client):
        def create_failing_provider(pid, creds):
            provider = MagicMock()
            if "cloudflare" in pid:
                provider.get_domains.side_effect = Exception("API Error")
            else:
                provider.get_domains.return_value = [{"name": "ok.com"}]
            return provider

        with patch("kaxorro.services.create_provider", side_effect=create_failing_provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = None
                # Should not raise, but log warning
                results = query_service(
                    mock_client, "domains", use_cache=False, parallel=True
                )

        # Should have results from the successful provider
        assert len(results) >= 1


class TestQueryServiceSequential:
    """Tests for sequential query execution."""

    def test_sequential_default(self, mock_client, mock_provider):
        with patch("kaxorro.services.create_provider", return_value=mock_provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = None
                results = query_service(mock_client, "domains", use_cache=False, parallel=False)

        assert len(results) == 2


class TestQuerySingleProvider:
    """Tests for single provider query."""

    def test_provider_not_configured(self, mock_client):
        result = _query_single_provider(mock_client, "domains", "nonexistent")
        assert result == []

    def test_provider_not_implemented(self, mock_client):
        provider = MagicMock()
        provider.get_vms.side_effect = NotImplementedError("Not supported")

        with patch("kaxorro.services.create_provider", return_value=provider):
            # Cloudflare doesn't support vms, should return empty
            result = _query_single_provider(mock_client, "vms", "cloudflare")
            assert result == []

    def test_provider_error_raises(self, mock_client):
        provider = MagicMock()
        provider.get_domains.side_effect = Exception("API Error")

        with patch("kaxorro.services.create_provider", return_value=provider):
            with pytest.raises(Exception, match="API Error"):
                _query_single_provider(mock_client, "domains", "cloudflare")


class TestQueryServiceAsync:
    """Tests for async service queries."""

    @pytest.mark.asyncio
    async def test_async_query_domains(self, mock_client, mock_provider):
        with patch("kaxorro.services.create_provider", return_value=mock_provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = None
                results = await query_service_async(mock_client, "domains", use_cache=False)

        assert len(results) == 2

    @pytest.mark.asyncio
    async def test_async_uses_cache(self, mock_client):
        cached_data = [{"id": "cached", "name": "cached.com"}]

        with patch("kaxorro.services.get_cache") as mock_cache:
            mock_cache.return_value.get.return_value = cached_data
            results = await query_service_async(mock_client, "domains", use_cache=True)

        assert results == cached_data

    @pytest.mark.asyncio
    async def test_async_handles_provider_errors(self, mock_client):
        def create_failing_provider(pid, creds):
            provider = MagicMock()
            provider.get_domains.side_effect = Exception("API Error")
            return provider

        with patch("kaxorro.services.create_provider", side_effect=create_failing_provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = None
                # Should not raise, errors are logged
                results = await query_service_async(mock_client, "domains", use_cache=False)

        assert results == []

    @pytest.mark.asyncio
    async def test_async_no_providers_raises(self):
        client = ClientConfig(
            name="empty",
            providers={},
            use={},
        )

        with patch("kaxorro.services.get_cache") as mock_cache:
            mock_cache.return_value.get.return_value = None
            with pytest.raises(ServiceNotAvailableError):
                await query_service_async(client, "domains", use_cache=False)


class TestQueryServiceAllServices:
    """Tests for all service types."""

    @pytest.fixture
    def full_client(self):
        return ClientConfig(
            name="full-client",
            providers={
                "cloudflare": {"api_token": "test"},
            },
            use={
                "domains": ["cloudflare"],
                "hosts": ["cloudflare"],
            },
        )

    def test_query_hosts_with_domain(self, full_client):
        provider = MagicMock()
        provider.get_hosts.return_value = [{"name": "www", "type": "A"}]

        with patch("kaxorro.services.create_provider", return_value=provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = None
                results = query_service(
                    full_client, "hosts", use_cache=False, domain="example.com"
                )

        provider.get_hosts.assert_called_once_with("example.com")
        assert len(results) == 1

    def test_query_unknown_service(self, full_client):
        """Test that querying an unknown service raises ServiceNotAvailableError."""
        from kaxorro.exceptions import ServiceNotAvailableError

        provider = MagicMock()

        with patch("kaxorro.services.create_provider", return_value=provider):
            with patch("kaxorro.services.get_cache") as mock_cache:
                mock_cache.return_value.get.return_value = None
                with pytest.raises(ServiceNotAvailableError):
                    query_service(full_client, "unknown", use_cache=False)
