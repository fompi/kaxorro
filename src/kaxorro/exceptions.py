"""Custom exceptions for kaxorro."""

from typing import List, Optional


class KaxorroError(Exception):
    """Base exception for kaxorro."""
    pass


class ConfigError(KaxorroError):
    """Configuration related errors."""
    pass


class ConfigNotFoundError(ConfigError):
    """Configuration file not found."""
    pass


class ClientNotFoundError(ConfigError):
    """Client not found in configuration."""
    pass


class ProviderNotFoundError(ConfigError):
    """Provider not found."""
    pass


class ProviderNotConfiguredError(ConfigError):
    """Provider not configured for client."""
    pass


class ServiceNotFoundError(ConfigError):
    """Service not found."""
    pass


class ServiceNotAvailableError(ConfigError):
    """Service not available for any configured provider."""
    pass


class AuthenticationError(KaxorroError):
    """Authentication failed with provider."""
    pass


class APIError(KaxorroError):
    """API request failed."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


class InvalidFieldError(KaxorroError):
    """Invalid field specified in --format."""

    def __init__(self, invalid_fields: List[str], available_fields: List[str]):
        self.invalid_fields = invalid_fields
        self.available_fields = available_fields
        fields_str = ", ".join(invalid_fields)
        available_str = ", ".join(available_fields)
        super().__init__(
            f"Invalid field(s): {fields_str}\n"
            f"Available fields: {available_str}"
        )
