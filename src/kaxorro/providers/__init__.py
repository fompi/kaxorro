"""Provider implementations."""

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

# Optional AWS provider (requires boto3)
try:
    from .aws_route53 import AWSRoute53Provider
    PROVIDER_CLASSES["aws-route53"] = AWSRoute53Provider
except ImportError:
    pass  # boto3 not installed


def get_provider_class(provider_id: str) -> Type[BaseProvider]:
    """Get the provider class for a provider ID.

    Handles multi-instance providers (e.g., "xcp-ng:myserver" -> XCPngProvider).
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
    """Create a provider instance with credentials.

    Args:
        provider_id: The provider identifier (can include instance name like "xcp-ng:myserver")
        credentials: Provider credentials
        test_mode: If True, use short timeout for credential validation
    """
    cls = get_provider_class(provider_id)

    # For multi-instance providers, pass instance name in credentials
    if ":" in provider_id:
        instance_name = provider_id.split(":", 1)[1]
        credentials = {**credentials, "_instance_name": instance_name}

    return cls(credentials, test_mode=test_mode)
