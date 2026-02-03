"""Service aggregation layer."""

from typing import Any, Dict, List, Optional

from ..cache import get_cache
from ..config import ClientConfig
from ..debug import debug_log
from ..exceptions import ServiceNotAvailableError
from ..providers import create_provider
from ..registry import get_service, providers_for_service


def query_service(
    client: ClientConfig,
    service: str,
    use_cache: bool = True,
    refresh: bool = False,
    **kwargs: Any,
) -> List[Dict[str, Any]]:
    """
    Query a service across all relevant providers.

    Args:
        client: Client configuration
        service: Service name (domains, hosts, vms, pcs)
        use_cache: Whether to use cache (default: True)
        refresh: Force refresh, ignoring cache (default: False)
        **kwargs: Additional arguments for the service (e.g., domain for hosts)

    Returns:
        Aggregated results from all providers
    """
    # Try cache first (unless refresh is requested)
    if use_cache and not refresh:
        cache = get_cache()
        cached = cache.get(client.name, service, **kwargs)
        if cached is not None:
            return cached

    # Get providers to use for this service
    provider_ids = client.get_providers_for_service(service)

    if not provider_ids:
        # Check if any configured provider could offer this service
        possible = providers_for_service(service)
        configured = list(client.providers.keys())
        available = [p for p in possible if p in configured]

        if not available:
            raise ServiceNotAvailableError(
                f"No providers configured for service '{service}'. "
                f"Providers that support '{service}': {', '.join(possible)}"
            )

    all_results: List[Dict[str, Any]] = []

    for provider_id in provider_ids:
        if provider_id not in client.providers:
            continue

        credentials = client.get_provider_credentials(provider_id)
        provider = create_provider(provider_id, credentials)

        try:
            with provider:
                if service == "domains":
                    results = provider.get_domains()
                elif service == "hosts":
                    domain = kwargs.get("domain")
                    results = provider.get_hosts(domain)
                elif service == "vms":
                    results = provider.get_vms()
                elif service == "pcs":
                    results = provider.get_pcs()
                else:
                    continue

                all_results.extend(results)
        except NotImplementedError:
            # Provider doesn't support this service, skip
            continue

    # Store in cache
    if use_cache:
        cache = get_cache()
        cache.set(client.name, service, all_results, **kwargs)

    return all_results
