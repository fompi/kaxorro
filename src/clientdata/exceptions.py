"""Custom exceptions for clientdata."""

from typing import Optional


class ClientDataError(Exception):
    """Base exception for clientdata."""

    pass


class ConfigError(ClientDataError):
    """Configuration related errors."""

    pass


class ConfigNotFoundError(ConfigError):
    """Configuration file not found."""

    pass


class ClientNotFoundError(ConfigError):
    """Client not found in configuration."""

    pass


class ProviderNotConfiguredError(ConfigError):
    """Provider not configured for client."""

    pass


class AuthenticationError(ClientDataError):
    """Authentication failed with provider."""

    pass


class APIError(ClientDataError):
    """API request failed."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code
