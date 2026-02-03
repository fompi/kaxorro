"""Custom exceptions for kaxorro.

This module defines the exception hierarchy used throughout kaxorro.
All exceptions inherit from KaxorroError for easy catching.

Exception Hierarchy:
    KaxorroError
    ├── ConfigError
    │   ├── ConfigNotFoundError
    │   ├── ClientNotFoundError
    │   ├── ProviderNotConfiguredError
    │   ├── ServiceNotFoundError
    │   └── ServiceNotAvailableError
    ├── AuthenticationError
    ├── APIError
    └── InvalidFieldError
"""

from typing import List, Optional


class KaxorroError(Exception):
    """Base exception for all kaxorro errors.

    All custom exceptions in kaxorro inherit from this class,
    making it easy to catch any kaxorro-related error.

    Example:
        >>> try:
        ...     config.get_client("nonexistent")
        ... except KaxorroError as e:
        ...     print(f"Kaxorro error: {e}")
    """

    pass


class ConfigError(KaxorroError):
    """Configuration related errors.

    Base class for all configuration-related exceptions.
    """

    pass


class ConfigNotFoundError(ConfigError):
    """Configuration file not found.

    Raised when the configuration file (~/.kaxorro.yaml) doesn't exist
    and is required for an operation.
    """

    pass


class ClientNotFoundError(ConfigError):
    """Client not found in configuration.

    Raised when attempting to access a client that doesn't exist
    in the configuration.

    Example:
        >>> config.get_client("nonexistent")
        ClientNotFoundError: Client 'nonexistent' not found
    """

    pass


class ProviderNotConfiguredError(ConfigError):
    """Provider not configured for client.

    Raised when attempting to use a provider that hasn't been
    configured for the specified client.
    """

    pass


class ServiceNotFoundError(ConfigError):
    """Service not found.

    Raised when attempting to query a service that doesn't exist.
    Valid services are: domains, hosts, vms, pcs.
    """

    pass


class ServiceNotAvailableError(ConfigError):
    """Service not available for any configured provider.

    Raised when a client doesn't have any providers configured
    that support the requested service.
    """

    pass


class AuthenticationError(KaxorroError):
    """Authentication failed with provider.

    Raised when credentials are invalid or expired for a provider.
    """

    pass


class APIError(KaxorroError):
    """API request failed.

    Raised when an API request to a provider fails.

    Attributes:
        status_code: HTTP status code if available, None otherwise.

    Example:
        >>> try:
        ...     provider.get_domains()
        ... except APIError as e:
        ...     print(f"API failed with status {e.status_code}: {e}")
    """

    def __init__(self, message: str, status_code: Optional[int] = None):
        """Initialize APIError.

        Args:
            message: Error message describing what went wrong.
            status_code: HTTP status code if available.
        """
        super().__init__(message)
        self.status_code = status_code


class InvalidFieldError(KaxorroError):
    """Invalid field specified in --format option.

    Raised when the user specifies a field in --format that doesn't
    exist in the output data.

    Attributes:
        invalid_fields: List of field names that are invalid.
        available_fields: List of valid field names.
    """

    def __init__(self, invalid_fields: List[str], available_fields: List[str]):
        """Initialize InvalidFieldError.

        Args:
            invalid_fields: List of field names that are invalid.
            available_fields: List of valid field names that can be used.
        """
        self.invalid_fields = invalid_fields
        self.available_fields = available_fields
        fields_str = ", ".join(invalid_fields)
        available_str = ", ".join(available_fields)
        super().__init__(
            f"Invalid field(s): {fields_str}\n" f"Available fields: {available_str}"
        )
