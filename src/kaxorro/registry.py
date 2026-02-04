"""Provider and service registry.

This module defines the central registry of supported providers and
services. It serves as the source of truth for what providers exist,
what services they support, what credentials they need, and how to
display service data.

The registry is used throughout kaxorro to:
- Validate provider names and credentials
- Determine which providers support which services
- Get display configuration for output formatting
- Provide help text and URLs for credential setup

Provider Structure:
    Each provider entry contains:
    - ``name``: Human-readable provider name
    - ``services``: List of services it supports (domains, hosts, vms, pcs)
    - ``credentials``: List of required credential field names
    - ``credential_prompts``: Human-readable prompts for each credential
    - ``help_url``: URL where credentials can be obtained
    - ``help_text``: Brief instructions for getting credentials
    - ``multi_instance``: (optional) If True, allows named instances
    - ``instance_prefix``: (optional) Prefix for auto-naming instances

Service Structure:
    Each service entry contains:
    - ``name``: Human-readable service name
    - ``description``: Brief description of the service
    - ``default_columns``: Columns shown in normal output
    - ``all_columns``: All available columns for --full output
    - ``simple_field``: Field used for --simple output

Multi-Instance Providers:
    Some providers (like xcp-ng) support multiple named instances.
    This allows connecting to multiple servers of the same type.
    Provider IDs for instances use the format: ``base-id:instance-name``
    Example: ``xcp-ng:production``, ``xcp-ng:staging``

Example:
    >>> from kaxorro.registry import get_provider, providers_for_service
    >>> get_provider("cloudflare")
    {'name': 'Cloudflare', 'services': ['domains', 'hosts'], ...}
    >>> providers_for_service("domains")
    ['cloudflare', 'aws-route53']
"""

from typing import Any, Dict, List

# Provider definitions
PROVIDERS: Dict[str, Dict[str, Any]] = {
    "cloudflare": {
        "name": "Cloudflare",
        "services": ["domains", "hosts"],
        "credentials": ["api_token"],
        "credential_prompts": {
            "api_token": "API Token",
        },
        "help_url": "https://dash.cloudflare.com/profile/api-tokens",
        "help_text": "Create token with Zone:Read and DNS:Read permissions",
    },
    "hetzner-cloud": {
        "name": "Hetzner Cloud",
        "services": ["vms"],
        "credentials": ["token"],
        "credential_prompts": {
            "token": "API Token",
        },
        "help_url": "https://console.hetzner.cloud → Project → Security → API Tokens",
        "help_text": "Create a Read-only token",
    },
    "hetzner-robot": {
        "name": "Hetzner Robot",
        "services": ["pcs"],
        "credentials": ["user", "password"],
        "credential_prompts": {
            "user": "Username (e.g., #ws+12345)",
            "password": "Password",
        },
        "help_url": "https://robot.hetzner.com → Settings → Webservice and app settings",
        "help_text": "Create webservice user credentials",
    },
    "aws-route53": {
        "name": "AWS Route53",
        "services": ["domains", "hosts"],
        "credentials": ["access_key_id", "secret_access_key", "region"],
        "credential_prompts": {
            "access_key_id": "Access Key ID",
            "secret_access_key": "Secret Access Key",
            "region": "Region (default: us-east-1)",
        },
        "help_url": "https://console.aws.amazon.com/iam/home#/security_credentials",
        "help_text": "Create IAM user with Route53ReadOnlyAccess policy",
    },
    "xcp-ng": {
        "name": "XCP-ng / Xen",
        "services": ["vms", "pcs"],
        "credentials": ["url", "user", "password"],
        "credential_prompts": {
            "url": "Host URL (e.g., https://192.168.1.100 or xen.local)",
            "user": "Username (default: root)",
            "password": "Password",
        },
        "help_url": "https://xcp-ng.org/docs/api.html",
        "help_text": "Connect to XCP-ng/Xen via XAPI. Self-signed certs are allowed.",
        "multi_instance": True,
        "instance_prefix": "xen",
    },
}
"""Registry of supported cloud providers.

Each provider is keyed by its ID and contains configuration for:
- Supported services
- Required credentials
- Help text for obtaining credentials
- Multi-instance support (if applicable)
"""

# Service definitions
SERVICES: Dict[str, Dict[str, Any]] = {
    "domains": {
        "name": "Domains",
        "description": "DNS zones / domain names",
        "default_columns": ["name", "status", "provider"],
        "all_columns": ["id", "name", "status", "paused", "name_servers", "created_on", "provider"],
        "simple_field": "name",
    },
    "hosts": {
        "name": "Hosts (DNS Records)",
        "description": "DNS records within a domain",
        "default_columns": ["type", "name", "content", "ttl", "proxied"],
        "all_columns": ["id", "type", "name", "content", "ttl", "proxied", "comment", "provider"],
        "simple_field": "name",
    },
    "vms": {
        "name": "Virtual Machines",
        "description": "Cloud VMs / virtual servers",
        "default_columns": ["name", "status", "cpus", "memory", "ip", "datacenter"],
        "all_columns": [
            "id", "name", "status", "type", "cpus", "memory", "disk",
            "datacenter", "location", "ip", "ipv6", "image", "os", "agent",
            "labels", "created", "rescue", "locked", "protected", "backup_window",
            "volumes", "load_balancers", "traffic_out", "traffic_in", "provider",
        ],
        "simple_field": "name",
    },
    "pcs": {
        "name": "Physical Servers",
        "description": "Dedicated / bare metal servers",
        "default_columns": ["name", "ip", "product", "datacenter", "status"],
        "all_columns": ["id", "name", "ip", "product", "datacenter", "status", "paid_until", "cpu_info", "provider"],
        "simple_field": "ip",
    },
}
"""Registry of supported service types.

Each service is keyed by its ID and contains:
- Display name and description
- Column configuration for output formatting
- Default field for simple output mode
"""


def get_provider(name: str) -> Dict[str, Any]:
    """Get provider definition by ID.

    Args:
        name: Provider ID (e.g., "cloudflare", "hetzner-cloud").

    Returns:
        Provider configuration dictionary.

    Raises:
        KeyError: If provider ID is not registered.

    Example:
        >>> provider = get_provider("cloudflare")
        >>> provider["name"]
        'Cloudflare'
        >>> provider["credentials"]
        ['api_token']
    """
    if name not in PROVIDERS:
        available = ", ".join(PROVIDERS.keys())
        raise KeyError(f"Unknown provider: {name}. Available: {available}")
    return PROVIDERS[name]


def get_service(name: str) -> Dict[str, Any]:
    """Get service definition by ID.

    Args:
        name: Service ID (domains, hosts, vms, pcs).

    Returns:
        Service configuration dictionary.

    Raises:
        KeyError: If service ID is not registered.

    Example:
        >>> service = get_service("domains")
        >>> service["default_columns"]
        ['name', 'status', 'provider']
    """
    if name not in SERVICES:
        available = ", ".join(SERVICES.keys())
        raise KeyError(f"Unknown service: {name}. Available: {available}")
    return SERVICES[name]


def providers_for_service(service: str) -> List[str]:
    """Get list of providers that support a given service.

    Args:
        service: Service ID (domains, hosts, vms, pcs).

    Returns:
        List of provider IDs that support this service.

    Example:
        >>> providers_for_service("domains")
        ['cloudflare', 'aws-route53']
        >>> providers_for_service("vms")
        ['hetzner-cloud', 'xcp-ng']
    """
    return [
        name for name, info in PROVIDERS.items()
        if service in info["services"]
    ]


def services_for_provider(provider: str) -> List[str]:
    """Get list of services a provider supports.

    Args:
        provider: Provider ID.

    Returns:
        List of service IDs the provider supports.
        Empty list if provider is not registered.

    Example:
        >>> services_for_provider("cloudflare")
        ['domains', 'hosts']
        >>> services_for_provider("xcp-ng")
        ['vms', 'pcs']
    """
    return PROVIDERS.get(provider, {}).get("services", [])


def list_providers() -> List[Dict[str, Any]]:
    """List all registered providers with their configuration.

    Returns:
        List of provider dictionaries, each including an "id" key.

    Example:
        >>> providers = list_providers()
        >>> providers[0]["id"]
        'cloudflare'
    """
    return [
        {"id": name, **info}
        for name, info in PROVIDERS.items()
    ]


def list_services() -> List[Dict[str, Any]]:
    """List all registered services with supporting providers.

    Returns:
        List of service dictionaries with id, name, description,
        and list of supporting providers.

    Example:
        >>> services = list_services()
        >>> services[0]["id"]
        'domains'
        >>> "cloudflare" in services[0]["providers"]
        True
    """
    result = []
    for name, info in SERVICES.items():
        providers = providers_for_service(name)
        result.append({
            "id": name,
            "name": info["name"],
            "description": info["description"],
            "providers": providers,
        })
    return result


def is_multi_instance(provider_id: str) -> bool:
    """Check if a provider supports multiple named instances.

    Some providers (like xcp-ng) can be configured multiple times
    with different names to connect to different servers.

    Args:
        provider_id: Full or base provider ID.

    Returns:
        True if provider supports multiple instances.

    Example:
        >>> is_multi_instance("xcp-ng")
        True
        >>> is_multi_instance("xcp-ng:myserver")
        True
        >>> is_multi_instance("cloudflare")
        False
    """
    base_id = provider_id.split(":")[0]
    return PROVIDERS.get(base_id, {}).get("multi_instance", False)


def get_base_provider_id(provider_id: str) -> str:
    """Extract base provider ID from a potentially named instance.

    For multi-instance providers, the ID may include an instance name
    after a colon. This function extracts just the base provider ID.

    Args:
        provider_id: Full provider ID (may include instance name).

    Returns:
        Base provider ID without instance name.

    Example:
        >>> get_base_provider_id("xcp-ng:myserver")
        'xcp-ng'
        >>> get_base_provider_id("cloudflare")
        'cloudflare'
    """
    return provider_id.split(":")[0]


def get_instance_name(provider_id: str) -> str:
    """Extract instance name from a multi-instance provider ID.

    Args:
        provider_id: Full provider ID (may include instance name).

    Returns:
        Instance name, or empty string if not a named instance.

    Example:
        >>> get_instance_name("xcp-ng:production")
        'production'
        >>> get_instance_name("cloudflare")
        ''
    """
    parts = provider_id.split(":", 1)
    return parts[1] if len(parts) > 1 else ""


def make_provider_id(base_id: str, instance_name: str = "") -> str:
    """Create a full provider ID from base ID and instance name.

    Args:
        base_id: Base provider ID (e.g., "xcp-ng").
        instance_name: Optional instance name.

    Returns:
        Full provider ID (e.g., "xcp-ng:production" or just "cloudflare").

    Example:
        >>> make_provider_id("xcp-ng", "production")
        'xcp-ng:production'
        >>> make_provider_id("cloudflare")
        'cloudflare'
    """
    if instance_name:
        return f"{base_id}:{instance_name}"
    return base_id
