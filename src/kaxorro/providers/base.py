"""Base provider class."""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


# Default timeouts (seconds)
DEFAULT_TIMEOUT = 30.0
TEST_TIMEOUT = 5.0  # Short timeout for credential validation


class BaseProvider(ABC):
    """Base class for all providers."""

    # Override in subclasses
    PROVIDER_ID: str = ""
    PROVIDER_NAME: str = ""

    def __init__(self, credentials: Dict[str, str], test_mode: bool = False):
        self.credentials = credentials
        self.test_mode = test_mode
        self._timeout = TEST_TIMEOUT if test_mode else DEFAULT_TIMEOUT

    @abstractmethod
    def test_connection(self) -> bool:
        """Test if credentials are valid. Returns True if OK."""
        pass

    def get_domains(self) -> List[Dict[str, Any]]:
        """Get list of domains. Override if provider supports domains."""
        raise NotImplementedError(f"{self.PROVIDER_NAME} does not support domains")

    def get_hosts(self, domain: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get DNS records. Override if provider supports hosts."""
        raise NotImplementedError(f"{self.PROVIDER_NAME} does not support hosts")

    def get_vms(self) -> List[Dict[str, Any]]:
        """Get virtual machines. Override if provider supports vms."""
        raise NotImplementedError(f"{self.PROVIDER_NAME} does not support vms")

    def get_pcs(self) -> List[Dict[str, Any]]:
        """Get physical servers. Override if provider supports pcs."""
        raise NotImplementedError(f"{self.PROVIDER_NAME} does not support pcs")

    def close(self) -> None:
        """Cleanup resources. Override if needed."""
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
