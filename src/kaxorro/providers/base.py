"""Base provider classes with sync and async support.

This module defines the abstract base classes that all providers must
inherit from. It establishes the interface contract and provides common
functionality like rate limiting and logging.

Classes:
    BaseProvider: Synchronous provider base class.
    AsyncBaseProvider: Asynchronous provider base class.

Implementation Guide:
    To create a new provider:
    1. Inherit from BaseProvider (or AsyncBaseProvider for async)
    2. Set PROVIDER_ID and PROVIDER_NAME class attributes
    3. Implement test_connection() method
    4. Override get_domains(), get_hosts(), get_vms(), get_pcs() as appropriate
    5. Override close() if cleanup is needed

Example:
    >>> class MyProvider(BaseProvider):
    ...     PROVIDER_ID = "myprovider"
    ...     PROVIDER_NAME = "My Provider"
    ...
    ...     def __init__(self, credentials, test_mode=False):
    ...         super().__init__(credentials, test_mode)
    ...         self._client = SomeClient(credentials["api_key"])
    ...
    ...     def test_connection(self):
    ...         try:
    ...             self._client.ping()
    ...             return True
    ...         except Exception:
    ...             return False
    ...
    ...     def get_domains(self):
    ...         return [{"name": d.name, ...} for d in self._client.domains()]

Timeouts:
    - Normal mode: 30 seconds (DEFAULT_TIMEOUT)
    - Test mode: 5 seconds (TEST_TIMEOUT)

    Test mode is used during credential validation to fail fast.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from ..logging import get_logger
from ..ratelimit import get_rate_limiter

# Default timeouts (seconds)
DEFAULT_TIMEOUT = 30.0
"""Default request timeout for normal operations."""

TEST_TIMEOUT = 5.0
"""Short timeout for credential validation in test mode."""


class BaseProvider(ABC):
    """Abstract base class for synchronous providers.

    All synchronous provider implementations must inherit from this class
    and implement the required methods.

    Attributes:
        PROVIDER_ID: Unique identifier for the provider (class attribute).
        PROVIDER_NAME: Human-readable name (class attribute).
        credentials: Dictionary of credentials passed during init.
        test_mode: Whether running in test mode (shorter timeouts).

    The class supports context manager usage for automatic cleanup:

        >>> with provider:
        ...     domains = provider.get_domains()

    Subclasses should:
        - Set PROVIDER_ID and PROVIDER_NAME class attributes
        - Implement test_connection()
        - Override service methods as appropriate
        - Override close() if cleanup is needed
    """

    PROVIDER_ID: str = ""
    """Unique identifier for this provider type."""

    PROVIDER_NAME: str = ""
    """Human-readable name for display."""

    def __init__(self, credentials: Dict[str, str], test_mode: bool = False):
        """Initialize the provider with credentials.

        Args:
            credentials: Dictionary of credentials (keys depend on provider).
            test_mode: If True, use shorter timeouts for quick validation.
        """
        self.credentials = credentials
        self.test_mode = test_mode
        self._timeout = TEST_TIMEOUT if test_mode else DEFAULT_TIMEOUT
        self._log = get_logger(f"provider.{self.PROVIDER_ID}")
        self._rate_limiter = get_rate_limiter()

    def _acquire_rate_limit(self, tokens: int = 1) -> bool:
        """Acquire rate limit tokens before making a request.

        Blocks until tokens are available (unless rate limiting is disabled).

        Args:
            tokens: Number of tokens to acquire (default: 1).

        Returns:
            True if tokens were acquired.
        """
        return self._rate_limiter.acquire(self.PROVIDER_ID, tokens)

    @abstractmethod
    def test_connection(self) -> bool:
        """Test if the credentials are valid.

        Should make a minimal API call to verify authentication works.

        Returns:
            True if credentials are valid, False otherwise.
        """
        pass

    def get_domains(self) -> List[Dict[str, Any]]:
        """Get list of DNS zones/domains.

        Override in subclasses that support the domains service.

        Returns:
            List of domain dictionaries with standard fields:
            - id: Unique identifier
            - name: Domain name
            - status: Active/paused/etc
            - provider: Provider ID

        Raises:
            NotImplementedError: If provider doesn't support domains.
        """
        raise NotImplementedError(f"{self.PROVIDER_NAME} does not support domains")

    def get_hosts(self, domain: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get DNS records (hosts).

        Override in subclasses that support the hosts service.

        Args:
            domain: Optional domain name to filter records.
                    If None, returns records from all domains.

        Returns:
            List of DNS record dictionaries with standard fields:
            - id: Unique identifier
            - type: Record type (A, AAAA, CNAME, etc)
            - name: Record name
            - content: Record value
            - ttl: Time to live
            - provider: Provider ID

        Raises:
            NotImplementedError: If provider doesn't support hosts.
        """
        raise NotImplementedError(f"{self.PROVIDER_NAME} does not support hosts")

    def get_vms(self) -> List[Dict[str, Any]]:
        """Get virtual machines/cloud servers.

        Override in subclasses that support the vms service.

        Returns:
            List of VM dictionaries with standard fields:
            - id: Unique identifier
            - name: VM name
            - status: Running/stopped/etc
            - type: Instance type
            - ip: Primary IP address
            - provider: Provider ID

        Raises:
            NotImplementedError: If provider doesn't support vms.
        """
        raise NotImplementedError(f"{self.PROVIDER_NAME} does not support vms")

    def get_pcs(self) -> List[Dict[str, Any]]:
        """Get physical/dedicated servers.

        Override in subclasses that support the pcs service.

        Returns:
            List of server dictionaries with standard fields:
            - id: Unique identifier
            - name: Server name
            - ip: Primary IP address
            - status: Online/offline/etc
            - provider: Provider ID

        Raises:
            NotImplementedError: If provider doesn't support pcs.
        """
        raise NotImplementedError(f"{self.PROVIDER_NAME} does not support pcs")

    def close(self) -> None:
        """Clean up resources (HTTP clients, connections, etc).

        Override in subclasses that need cleanup. Called automatically
        when using the provider as a context manager.
        """
        pass

    def __enter__(self):
        """Enter context manager."""
        return self

    def __exit__(self, *args):
        """Exit context manager, calling close()."""
        self.close()


class AsyncBaseProvider(ABC):
    """Abstract base class for asynchronous providers.

    Similar to BaseProvider but with async methods. Use this for providers
    that have native async support (e.g., using aiohttp).

    Attributes:
        PROVIDER_ID: Unique identifier for the provider (class attribute).
        PROVIDER_NAME: Human-readable name (class attribute).
        credentials: Dictionary of credentials passed during init.
        test_mode: Whether running in test mode (shorter timeouts).

    The class supports async context manager usage:

        >>> async with provider:
        ...     domains = await provider.get_domains()
    """

    PROVIDER_ID: str = ""
    """Unique identifier for this provider type."""

    PROVIDER_NAME: str = ""
    """Human-readable name for display."""

    def __init__(self, credentials: Dict[str, str], test_mode: bool = False):
        """Initialize the async provider with credentials.

        Args:
            credentials: Dictionary of credentials (keys depend on provider).
            test_mode: If True, use shorter timeouts for quick validation.
        """
        self.credentials = credentials
        self.test_mode = test_mode
        self._timeout = TEST_TIMEOUT if test_mode else DEFAULT_TIMEOUT
        self._log = get_logger(f"provider.{self.PROVIDER_ID}")
        self._rate_limiter = get_rate_limiter()

    def _acquire_rate_limit(self, tokens: int = 1) -> bool:
        """Acquire rate limit tokens before making a request.

        Note: This is synchronous even in async providers.
        The rate limiter itself is thread-safe.

        Args:
            tokens: Number of tokens to acquire (default: 1).

        Returns:
            True if tokens were acquired.
        """
        return self._rate_limiter.acquire(self.PROVIDER_ID, tokens)

    @abstractmethod
    async def test_connection(self) -> bool:
        """Test if the credentials are valid (async).

        Returns:
            True if credentials are valid, False otherwise.
        """
        pass

    async def get_domains(self) -> List[Dict[str, Any]]:
        """Get list of DNS zones/domains (async).

        Raises:
            NotImplementedError: If provider doesn't support domains.
        """
        raise NotImplementedError(f"{self.PROVIDER_NAME} does not support domains")

    async def get_hosts(self, domain: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get DNS records (async).

        Raises:
            NotImplementedError: If provider doesn't support hosts.
        """
        raise NotImplementedError(f"{self.PROVIDER_NAME} does not support hosts")

    async def get_vms(self) -> List[Dict[str, Any]]:
        """Get virtual machines (async).

        Raises:
            NotImplementedError: If provider doesn't support vms.
        """
        raise NotImplementedError(f"{self.PROVIDER_NAME} does not support vms")

    async def get_pcs(self) -> List[Dict[str, Any]]:
        """Get physical servers (async).

        Raises:
            NotImplementedError: If provider doesn't support pcs.
        """
        raise NotImplementedError(f"{self.PROVIDER_NAME} does not support pcs")

    async def close(self) -> None:
        """Clean up resources (async).

        Called automatically when using async context manager.
        """
        pass

    async def __aenter__(self):
        """Enter async context manager."""
        return self

    async def __aexit__(self, *args):
        """Exit async context manager, calling close()."""
        await self.close()
