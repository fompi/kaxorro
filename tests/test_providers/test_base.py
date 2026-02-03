"""Tests for base provider classes."""

import pytest
from unittest.mock import MagicMock, patch

from kaxorro.providers.base import (
    BaseProvider,
    AsyncBaseProvider,
    DEFAULT_TIMEOUT,
    TEST_TIMEOUT,
)


class ConcreteProvider(BaseProvider):
    """Concrete implementation for testing."""

    PROVIDER_ID = "test"
    PROVIDER_NAME = "Test Provider"

    def test_connection(self) -> bool:
        return True


class ConcreteAsyncProvider(AsyncBaseProvider):
    """Concrete async implementation for testing."""

    PROVIDER_ID = "test-async"
    PROVIDER_NAME = "Test Async Provider"

    async def test_connection(self) -> bool:
        return True


class TestBaseProvider:
    """Tests for BaseProvider class."""

    def test_init_default(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = ConcreteProvider({"api_key": "test"})
                assert provider.credentials == {"api_key": "test"}
                assert provider.test_mode is False
                assert provider._timeout == DEFAULT_TIMEOUT

    def test_init_test_mode(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = ConcreteProvider({"api_key": "test"}, test_mode=True)
                assert provider.test_mode is True
                assert provider._timeout == TEST_TIMEOUT

    def test_test_connection(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = ConcreteProvider({})
                assert provider.test_connection() is True

    def test_get_domains_not_implemented(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = ConcreteProvider({})
                with pytest.raises(NotImplementedError):
                    provider.get_domains()

    def test_get_hosts_not_implemented(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = ConcreteProvider({})
                with pytest.raises(NotImplementedError):
                    provider.get_hosts()

    def test_get_vms_not_implemented(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = ConcreteProvider({})
                with pytest.raises(NotImplementedError):
                    provider.get_vms()

    def test_get_pcs_not_implemented(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = ConcreteProvider({})
                with pytest.raises(NotImplementedError):
                    provider.get_pcs()

    def test_close(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = ConcreteProvider({})
                provider.close()  # Should not raise

    def test_context_manager(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                with ConcreteProvider({}) as provider:
                    assert provider is not None

    def test_acquire_rate_limit(self):
        mock_limiter = MagicMock()
        mock_limiter.acquire.return_value = True

        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter", return_value=mock_limiter):
                provider = ConcreteProvider({})
                result = provider._acquire_rate_limit(1)

                assert result is True
                mock_limiter.acquire.assert_called_once_with("test", 1)


class TestAsyncBaseProvider:
    """Tests for AsyncBaseProvider class."""

    def test_init(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = ConcreteAsyncProvider({"api_key": "test"})
                assert provider.credentials == {"api_key": "test"}
                assert provider._timeout == DEFAULT_TIMEOUT

    def test_init_test_mode(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = ConcreteAsyncProvider({}, test_mode=True)
                assert provider._timeout == TEST_TIMEOUT

    @pytest.mark.asyncio
    async def test_test_connection(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = ConcreteAsyncProvider({})
                result = await provider.test_connection()
                assert result is True

    @pytest.mark.asyncio
    async def test_get_domains_not_implemented(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = ConcreteAsyncProvider({})
                with pytest.raises(NotImplementedError):
                    await provider.get_domains()

    @pytest.mark.asyncio
    async def test_get_hosts_not_implemented(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = ConcreteAsyncProvider({})
                with pytest.raises(NotImplementedError):
                    await provider.get_hosts()

    @pytest.mark.asyncio
    async def test_get_vms_not_implemented(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = ConcreteAsyncProvider({})
                with pytest.raises(NotImplementedError):
                    await provider.get_vms()

    @pytest.mark.asyncio
    async def test_get_pcs_not_implemented(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = ConcreteAsyncProvider({})
                with pytest.raises(NotImplementedError):
                    await provider.get_pcs()

    @pytest.mark.asyncio
    async def test_close(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = ConcreteAsyncProvider({})
                await provider.close()  # Should not raise

    @pytest.mark.asyncio
    async def test_async_context_manager(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                async with ConcreteAsyncProvider({}) as provider:
                    assert provider is not None
