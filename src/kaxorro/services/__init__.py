"""Service aggregation layer with sync and async support.

This module provides the core service query functionality that aggregates
results from multiple providers. It handles caching, parallel execution,
and error handling for provider queries.

The service layer abstracts the details of individual providers and
presents a unified interface for querying infrastructure data.

Features:
    - Multi-provider aggregation (results from all providers combined)
    - Automatic caching with configurable TTL
    - Parallel execution using threads
    - Async execution using asyncio
    - Graceful error handling (failed providers don't break the query)

Supported Services:
    - ``domains``: DNS zones / domain names
    - ``hosts``: DNS records within a domain
    - ``vms``: Virtual machines / cloud servers
    - ``pcs``: Physical / dedicated servers

Requires Python 3.14+.

Example:
    >>> from kaxorro.config import Config
    >>> from kaxorro.services import query_service
    >>> config = Config()
    >>> client = config.get_client("acme")
    >>> # Query domains from all configured providers
    >>> domains = query_service(client, "domains")
    >>> # Query with parallel execution
    >>> vms = query_service(client, "vms", parallel=True)
    >>> # Force refresh (bypass cache)
    >>> hosts = query_service(client, "hosts", domain="example.com", refresh=True)

Async Example:
    >>> import asyncio
    >>> from kaxorro.services import query_service_async
    >>> async def main():
    ...     domains = await query_service_async(client, "domains")
    ...     return domains
    >>> asyncio.run(main())

Caching:
    Results are automatically cached with a configurable TTL (default: 300s).
    Use ``refresh=True`` to bypass the cache, or ``use_cache=False`` to
    disable caching entirely for a query.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from ..cache import get_cache
from ..config import ClientConfig
from ..exceptions import ServiceNotAvailableError
from ..logging import get_logger
from ..providers import create_provider
from ..registry import providers_for_service

log = get_logger(__name__)


def query_service(
    client: ClientConfig,
    service: str,
    use_cache: bool = True,
    refresh: bool = False,
    parallel: bool = False,
    max_workers: int = 4,
    **kwargs: Any,
) -> list[dict[str, Any]]:
    """Query a service across all relevant providers.

    This is the main entry point for querying infrastructure data.
    It aggregates results from all providers configured for the client
    that support the requested service.

    Args:
        client: Client configuration object.
        service: Service to query (domains, hosts, vms, pcs).
        use_cache: Whether to use/store cache (default: True).
        refresh: Force refresh, bypassing cache (default: False).
        parallel: Execute provider queries in parallel (default: False).
        max_workers: Maximum threads for parallel execution (default: 4).
        **kwargs: Service-specific arguments:
            - ``domain``: For hosts service, filter by domain name.

    Returns:
        List of result dictionaries from all providers. Each result
        includes a ``provider`` field indicating its source.

    Raises:
        ServiceNotAvailableError: If no providers are configured that
            support the requested service.

    Example:
        >>> # Simple query
        >>> domains = query_service(client, "domains")
        >>> # Query hosts for specific domain
        >>> hosts = query_service(client, "hosts", domain="example.com")
        >>> # Parallel execution for multiple providers
        >>> vms = query_service(client, "vms", parallel=True, max_workers=8)
    """
    log.debug(
        "query_service_start",
        client=client.name,
        service=service,
        use_cache=use_cache,
        refresh=refresh,
        parallel=parallel,
    )

    # Try cache first (unless refresh is requested)
    if use_cache and not refresh:
        cache = get_cache()
        cached = cache.get(client.name, service, **kwargs)
        if cached is not None:
            log.debug("cache_hit", client=client.name, service=service, items=len(cached))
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

    if parallel and len(provider_ids) > 1:
        all_results = _query_parallel(client, service, provider_ids, max_workers, **kwargs)
    else:
        all_results = _query_sequential(client, service, provider_ids, **kwargs)

    # Store in cache
    if use_cache:
        cache = get_cache()
        cache.set(client.name, service, all_results, **kwargs)

    log.debug("query_service_complete", client=client.name, service=service, items=len(all_results))
    return all_results


def _query_sequential(
    client: ClientConfig,
    service: str,
    provider_ids: list[str],
    **kwargs: Any,
) -> list[dict[str, Any]]:
    """Query providers sequentially, one at a time.

    Args:
        client: Client configuration object.
        service: Service to query.
        provider_ids: List of provider IDs to query.
        **kwargs: Service-specific arguments.

    Returns:
        Aggregated results from all providers.
    """
    all_results: list[dict[str, Any]] = []

    for provider_id in provider_ids:
        results = _query_single_provider(client, service, provider_id, **kwargs)
        all_results.extend(results)

    return all_results


def _query_parallel(
    client: ClientConfig,
    service: str,
    provider_ids: list[str],
    max_workers: int,
    **kwargs: Any,
) -> list[dict[str, Any]]:
    """Query providers in parallel using a thread pool.

    Failed provider queries are logged but don't fail the entire operation.

    Args:
        client: Client configuration object.
        service: Service to query.
        provider_ids: List of provider IDs to query.
        max_workers: Maximum concurrent threads.
        **kwargs: Service-specific arguments.

    Returns:
        Aggregated results from successful provider queries.
    """
    all_results: list[dict[str, Any]] = []

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(_query_single_provider, client, service, pid, **kwargs): pid
            for pid in provider_ids
        }

        for future in as_completed(futures):
            provider_id = futures[future]
            try:
                results = future.result()
                all_results.extend(results)
            except Exception as e:
                log.warning(
                    "provider_query_failed",
                    provider=provider_id,
                    error=str(e),
                )

    return all_results


def _query_single_provider(
    client: ClientConfig,
    service: str,
    provider_id: str,
    **kwargs: Any,
) -> list[dict[str, Any]]:
    """Query a single provider for service data.

    Args:
        client: Client configuration object.
        service: Service to query.
        provider_id: Provider ID to query.
        **kwargs: Service-specific arguments.

    Returns:
        List of results from the provider. Empty list if provider
        doesn't support the service or is not configured.

    Raises:
        Exception: Re-raised from provider (except NotImplementedError).
    """
    if provider_id not in client.providers:
        return []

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
                return []

            log.debug(
                "provider_query_complete",
                provider=provider_id,
                service=service,
                items=len(results),
            )
            return results
    except NotImplementedError:
        # Provider doesn't support this service, skip
        return []
    except Exception as e:
        log.warning("provider_query_error", provider=provider_id, error=str(e))
        raise


# =============================================================================
# ASYNC API
# =============================================================================


async def query_service_async(
    client: ClientConfig,
    service: str,
    use_cache: bool = True,
    refresh: bool = False,
    **kwargs: Any,
) -> list[dict[str, Any]]:
    """Query a service across all providers asynchronously.

    Similar to query_service() but uses asyncio for concurrent execution.
    Provider queries run concurrently using asyncio.gather().

    Note:
        Since most providers use synchronous HTTP clients, the async
        execution actually runs the sync code in a thread pool executor.
        This still provides concurrency benefits without blocking the
        event loop.

    Args:
        client: Client configuration object.
        service: Service to query (domains, hosts, vms, pcs).
        use_cache: Whether to use/store cache (default: True).
        refresh: Force refresh, bypassing cache (default: False).
        **kwargs: Service-specific arguments.

    Returns:
        List of result dictionaries from all providers.

    Raises:
        ServiceNotAvailableError: If no providers support the service.

    Example:
        >>> async def fetch_all():
        ...     domains = await query_service_async(client, "domains")
        ...     vms = await query_service_async(client, "vms")
        ...     return domains, vms
    """
    log.debug(
        "query_service_async_start",
        client=client.name,
        service=service,
        use_cache=use_cache,
        refresh=refresh,
    )

    # Try cache first (unless refresh is requested)
    if use_cache and not refresh:
        cache = get_cache()
        cached = cache.get(client.name, service, **kwargs)
        if cached is not None:
            log.debug("cache_hit", client=client.name, service=service, items=len(cached))
            return cached

    # Get providers to use for this service
    provider_ids = client.get_providers_for_service(service)

    if not provider_ids:
        possible = providers_for_service(service)
        configured = list(client.providers.keys())
        available = [p for p in possible if p in configured]

        if not available:
            raise ServiceNotAvailableError(
                f"No providers configured for service '{service}'. "
                f"Providers that support '{service}': {', '.join(possible)}"
            )

    # Query all providers concurrently
    tasks = [
        _query_single_provider_async(client, service, pid, **kwargs)
        for pid in provider_ids
    ]

    results_list = await asyncio.gather(*tasks, return_exceptions=True)

    all_results: list[dict[str, Any]] = []
    for i, result in enumerate(results_list):
        if isinstance(result, Exception):
            log.warning(
                "provider_query_failed_async",
                provider=provider_ids[i],
                error=str(result),
            )
        else:
            all_results.extend(result)

    # Store in cache
    if use_cache:
        cache = get_cache()
        cache.set(client.name, service, all_results, **kwargs)

    log.debug(
        "query_service_async_complete",
        client=client.name,
        service=service,
        items=len(all_results),
    )
    return all_results


async def _query_single_provider_async(
    client: ClientConfig,
    service: str,
    provider_id: str,
    **kwargs: Any,
) -> list[dict[str, Any]]:
    """Query a single provider asynchronously.

    Runs the synchronous provider code in a thread pool executor
    to avoid blocking the event loop.

    Args:
        client: Client configuration object.
        service: Service to query.
        provider_id: Provider ID to query.
        **kwargs: Service-specific arguments.

    Returns:
        List of results from the provider.
    """
    # Run sync provider in thread pool to not block event loop
    # Python 3.14+: prefer get_running_loop() over deprecated get_event_loop()
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(
        None,
        _query_single_provider,
        client,
        service,
        provider_id,
        **kwargs,
    )
