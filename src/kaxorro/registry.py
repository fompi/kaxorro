"""Provider and service registry."""

from typing import Dict, List, Any

# Provider definitions
# Each provider specifies:
#   - services: what services it can provide
#   - credentials: what credentials are needed
#   - credential_prompts: human-readable prompts for each credential
#   - help_url: where to get the credentials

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
        "multi_instance": True,  # Can have multiple instances with names
        "instance_prefix": "xen",  # Default prefix for auto-naming (xen#1, xen#2, etc.)
    },
    # Future providers:
    # "ovh": {
    #     "name": "OVH",
    #     "services": ["domains", "hosts", "vms", "pcs"],
    #     "credentials": ["app_key", "app_secret", "consumer_key"],
    #     ...
    # },
    # "porkbun": {
    #     "name": "Porkbun",
    #     "services": ["domains", "hosts"],
    #     "credentials": ["api_key", "secret_key"],
    #     ...
    # },
}

# Service definitions
# Each service specifies:
#   - name: human-readable name
#   - description: what it does
#   - default_columns: columns shown by default
#   - all_columns: all available columns
#   - simple_field: field used for --simple output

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
        "default_columns": ["name", "status", "type", "ip", "datacenter"],
        "all_columns": ["id", "name", "status", "type", "datacenter", "ip", "ipv6", "image", "provider"],
        "simple_field": "name",
    },
    "pcs": {
        "name": "Physical Servers",
        "description": "Dedicated / bare metal servers",
        "default_columns": ["name", "ip", "product", "datacenter", "status"],
        "all_columns": ["id", "name", "ip", "product", "datacenter", "status", "paid_until", "provider"],
        "simple_field": "ip",
    },
}


def get_provider(name: str) -> Dict[str, Any]:
    """Get provider definition by name."""
    if name not in PROVIDERS:
        available = ", ".join(PROVIDERS.keys())
        raise KeyError(f"Unknown provider: {name}. Available: {available}")
    return PROVIDERS[name]


def get_service(name: str) -> Dict[str, Any]:
    """Get service definition by name."""
    if name not in SERVICES:
        available = ", ".join(SERVICES.keys())
        raise KeyError(f"Unknown service: {name}. Available: {available}")
    return SERVICES[name]


def providers_for_service(service: str) -> List[str]:
    """Get list of providers that offer a service."""
    return [
        name for name, info in PROVIDERS.items()
        if service in info["services"]
    ]


def services_for_provider(provider: str) -> List[str]:
    """Get list of services a provider offers."""
    return PROVIDERS.get(provider, {}).get("services", [])


def list_providers() -> List[Dict[str, Any]]:
    """List all providers with their info."""
    return [
        {"id": name, **info}
        for name, info in PROVIDERS.items()
    ]


def list_services() -> List[Dict[str, Any]]:
    """List all services with their info."""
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
    """Check if a provider supports multiple instances."""
    # Handle both base id and instance id (e.g., "xcp-ng" or "xcp-ng:myserver")
    base_id = provider_id.split(":")[0]
    return PROVIDERS.get(base_id, {}).get("multi_instance", False)


def get_base_provider_id(provider_id: str) -> str:
    """Get base provider ID from potentially named instance.

    e.g., "xcp-ng:myserver" -> "xcp-ng"
         "cloudflare" -> "cloudflare"
    """
    return provider_id.split(":")[0]


def get_instance_name(provider_id: str) -> str:
    """Get instance name from provider ID.

    e.g., "xcp-ng:myserver" -> "myserver"
         "cloudflare" -> ""
    """
    parts = provider_id.split(":", 1)
    return parts[1] if len(parts) > 1 else ""


def make_provider_id(base_id: str, instance_name: str = "") -> str:
    """Create full provider ID from base and instance name."""
    if instance_name:
        return f"{base_id}:{instance_name}"
    return base_id
