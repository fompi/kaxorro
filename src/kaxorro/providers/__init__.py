"""Provider implementations.

This module is the entry point for the provider subsystem. It provides
a factory function for creating provider instances and exposes all
available provider classes.

Available Providers:
    - ``cloudflare``: Cloudflare DNS management (domains, hosts)
    - ``hetzner-cloud``: Hetzner Cloud virtual machines (vms)
    - ``hetzner-robot``: Hetzner dedicated servers (pcs)
    - ``aws-route53``: AWS Route53 DNS (domains, hosts) - requires boto3
    - ``xcp-ng``: XCP-ng/Xen virtualization (vms, pcs) - multi-instance

Example:
    >>> from kaxorro.providers import create_provider
    >>> provider = create_provider("cloudflare", {"api_token": "xxx"})
    >>> with provider:
    ...     domains = provider.get_domains()

Multi-Instance Providers:
    Some providers support multiple instances (e.g., multiple XCP-ng servers).
    Use the format ``base-id:instance-name`` for the provider ID:

    >>> provider = create_provider("xcp-ng:production", {
    ...     "url": "https://xen-prod.example.com",
    ...     "user": "root",
    ...     "password": "xxx"
    ... })

Optional Dependencies:
    - ``boto3``: Required for AWS Route53 provider
    - ``cryptography``: Required for encrypted config export
"""

from typing import Dict, Type

from .base import BaseProvider
from .cloudflare import CloudflareProvider
from .hetzner_cloud import HetznerCloudProvider
from .hetzner_robot import HetznerRobotProvider
from .xcp_ng import XCPngProvider

# Map provider ID to implementation class
PROVIDER_CLASSES: Dict[str, Type[BaseProvider]] = {
    "cloudflare": CloudflareProvider,
    "hetzner-cloud": HetznerCloudProvider,
    "hetzner-robot": HetznerRobotProvider,
    "xcp-ng": XCPngProvider,
}
"""Mapping of provider IDs to their implementation classes."""

# Optional AWS provider (requires boto3)
try:
    from .aws_route53 import AWSRoute53Provider
    PROVIDER_CLASSES["aws-route53"] = AWSRoute53Provider
except ImportError:
    pass  # boto3 not installed


def get_provider_class(provider_id: str) -> Type[BaseProvider]:
    """Get the provider class for a given provider ID.

    Handles multi-instance providers by extracting the base ID from
    formats like "xcp-ng:myserver".

    Args:
        provider_id: Provider identifier, optionally with instance name.

    Returns:
        The provider class (not an instance).

    Raises:
        KeyError: If provider ID is not registered.

    Example:
        >>> cls = get_provider_class("cloudflare")
        >>> cls
        <class 'kaxorro.providers.cloudflare.CloudflareProvider'>
        >>> cls = get_provider_class("xcp-ng:prod")  # Multi-instance
        >>> cls
        <class 'kaxorro.providers.xcp_ng.XCPngProvider'>
    """
    # Handle multi-instance providers (e.g., "xcp-ng:myserver")
    base_id = provider_id.split(":")[0]

    if base_id not in PROVIDER_CLASSES:
        available = ", ".join(PROVIDER_CLASSES.keys())
        raise KeyError(f"Unknown provider: {provider_id}. Available: {available}")
    return PROVIDER_CLASSES[base_id]


def create_provider(
    provider_id: str,
    credentials: Dict[str, str],
    test_mode: bool = False,
) -> BaseProvider:
    """Create and return a provider instance.

    This is the main factory function for creating providers. It handles
    looking up the correct class, passing credentials, and setting up
    multi-instance providers.

    Args:
        provider_id: Provider identifier. May include instance name for
            multi-instance providers (e.g., "xcp-ng:production").
        credentials: Dictionary of credentials for the provider.
        test_mode: If True, use shorter timeouts suitable for credential
            validation (default: False).

    Returns:
        Initialized provider instance ready for use.

    Raises:
        KeyError: If provider ID is not registered.

    Example:
        >>> provider = create_provider("cloudflare", {"api_token": "xxx"})
        >>> with provider:
        ...     if provider.test_connection():
        ...         domains = provider.get_domains()

        >>> # Multi-instance provider
        >>> provider = create_provider("xcp-ng:prod", {
        ...     "url": "https://xen.example.com",
        ...     "user": "root",
        ...     "password": "secret"
        ... })
    """
    cls = get_provider_class(provider_id)

    # For multi-instance providers, pass instance name in credentials
    if ":" in provider_id:
        instance_name = provider_id.split(":", 1)[1]
        credentials = {**credentials, "_instance_name": instance_name}

    return cls(credentials, test_mode=test_mode)
