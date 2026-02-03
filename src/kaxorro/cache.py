"""Query result caching with TTL.

This module provides a file-based cache for query results with
configurable TTL (time-to-live) and size limits. Cache entries
are stored as JSON files in ~/.kaxorro/cache/.

The cache automatically:
    - Expires entries based on TTL
    - Evicts oldest entries when max entries is exceeded
    - Evicts oldest entries when max size is exceeded

Example:
    >>> from kaxorro.cache import get_cache
    >>> cache = get_cache()
    >>> cache.set("acme", "domains", [{"name": "example.com"}])
    >>> data = cache.get("acme", "domains")
    >>> print(data)
    [{'name': 'example.com'}]

Constants:
    CACHE_DIR: Default cache directory (~/.kaxorro/cache)
    DEFAULT_TTL: Default time-to-live in seconds (300 = 5 minutes)
    DEFAULT_MAX_ENTRIES: Maximum number of cache entries (100)
    DEFAULT_MAX_SIZE_MB: Maximum total cache size in MB (50)
"""

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .debug import debug_log

CACHE_DIR = Path.home() / ".kaxorro" / "cache"
DEFAULT_TTL = 300  # 5 minutes
DEFAULT_MAX_ENTRIES = 100  # Maximum number of cache entries
DEFAULT_MAX_SIZE_MB = 50  # Maximum total cache size in MB


class QueryCache:
    """Cache for query results with TTL and size limits.

    This class manages a file-based cache where each entry is stored
    as a separate JSON file. Entries expire based on TTL and are
    automatically evicted when limits are exceeded.

    Attributes:
        cache_dir: Directory where cache files are stored.
        default_ttl: Default time-to-live for entries in seconds.
        max_entries: Maximum number of cache entries allowed.
        max_size_bytes: Maximum total cache size in bytes.

    Example:
        >>> cache = QueryCache(default_ttl=600)  # 10 minute TTL
        >>> cache.set("client1", "domains", data)
        >>> cached = cache.get("client1", "domains")
    """

    def __init__(
        self,
        cache_dir: Optional[Path] = None,
        default_ttl: int = DEFAULT_TTL,
        max_entries: int = DEFAULT_MAX_ENTRIES,
        max_size_mb: int = DEFAULT_MAX_SIZE_MB,
    ):
        """Initialize the cache.

        Args:
            cache_dir: Directory for cache files. Defaults to ~/.kaxorro/cache.
            default_ttl: Default TTL in seconds. Defaults to 300 (5 minutes).
            max_entries: Maximum number of entries. Defaults to 100.
            max_size_mb: Maximum total size in MB. Defaults to 50.
        """
        self.cache_dir = cache_dir or CACHE_DIR
        self.default_ttl = default_ttl
        self.max_entries = max_entries
        self.max_size_bytes = max_size_mb * 1024 * 1024
        self._ensure_dir()

    def _ensure_dir(self) -> None:
        """Ensure cache directory exists."""
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_key(self, client: str, service: str, **kwargs) -> str:
        """Generate unique cache key."""
        key_parts = [client, service, json.dumps(kwargs, sort_keys=True)]
        return hashlib.sha256(":".join(key_parts).encode()).hexdigest()[:16]

    def _cache_path(self, key: str) -> Path:
        """Get path for cache file."""
        return self.cache_dir / f"{key}.json"

    def get(self, client: str, service: str, **kwargs) -> Optional[List[Dict[str, Any]]]:
        """Get data from cache if not expired.

        Args:
            client: Client name.
            service: Service name (domains, hosts, vms, pcs).
            **kwargs: Additional parameters that were part of the query
                     (e.g., domain for hosts service).

        Returns:
            Cached data as a list of dicts, or None if not found/expired.
        """
        key = self._cache_key(client, service, **kwargs)
        path = self._cache_path(key)

        if not path.exists():
            debug_log(f"Cache miss: {client}/{service}")
            return None

        try:
            with open(path) as f:
                entry = json.load(f)

            # Check expiration
            age = time.time() - entry["timestamp"]
            if age > entry["ttl"]:
                debug_log(f"Cache expired: {client}/{service} (age={age:.0f}s, ttl={entry['ttl']}s)")
                path.unlink(missing_ok=True)
                return None

            debug_log(f"Cache hit: {client}/{service} (age={age:.0f}s)")
            return entry["data"]

        except (json.JSONDecodeError, KeyError, TypeError) as e:
            debug_log(f"Cache corrupt: {client}/{service} ({e})")
            path.unlink(missing_ok=True)
            return None

    def set(
        self,
        client: str,
        service: str,
        data: List[Dict[str, Any]],
        ttl: Optional[int] = None,
        **kwargs,
    ) -> None:
        """Store data in cache.

        Args:
            client: Client name.
            service: Service name (domains, hosts, vms, pcs).
            data: Data to cache as a list of dicts.
            ttl: Time-to-live in seconds. Uses default_ttl if not specified.
            **kwargs: Additional parameters that were part of the query.
        """
        key = self._cache_key(client, service, **kwargs)
        path = self._cache_path(key)

        entry = {
            "client": client,
            "service": service,
            "data": data,
            "timestamp": time.time(),
            "ttl": ttl or self.default_ttl,
            "kwargs": kwargs,
        }

        self._ensure_dir()
        with open(path, "w") as f:
            json.dump(entry, f)

        debug_log(f"Cache set: {client}/{service} (ttl={entry['ttl']}s, items={len(data)})")

        # Enforce cache limits
        self._enforce_limits()

    def invalidate(self, client: Optional[str] = None, service: Optional[str] = None) -> int:
        """Invalidate cache entries matching filters.

        Args:
            client: If provided, only invalidate entries for this client.
            service: If provided, only invalidate entries for this service.

        Returns:
            Number of entries that were removed.
        """
        count = 0

        for path in self.cache_dir.glob("*.json"):
            try:
                with open(path) as f:
                    entry = json.load(f)

                # Check if matches filter
                if client and entry.get("client") != client:
                    continue
                if service and entry.get("service") != service:
                    continue

                path.unlink()
                count += 1
                debug_log(f"Cache invalidated: {entry.get('client')}/{entry.get('service')}")

            except (json.JSONDecodeError, KeyError):
                # Corrupt entry, remove it
                path.unlink(missing_ok=True)
                count += 1

        return count

    def clear(self) -> int:
        """Clear all cache entries.

        Returns:
            Number of entries that were removed.
        """
        return self.invalidate()

    def _enforce_limits(self) -> int:
        """Enforce cache size and entry limits. Returns number of entries removed."""
        entries = self._get_sorted_entries()
        removed = 0

        # Remove expired entries first
        now = time.time()
        for entry in entries[:]:
            if entry["age"] > entry["ttl"]:
                entry["path"].unlink(missing_ok=True)
                entries.remove(entry)
                removed += 1
                debug_log(f"Cache evicted (expired): {entry['client']}/{entry['service']}")

        # Remove oldest entries if over max_entries limit
        while len(entries) > self.max_entries:
            oldest = entries.pop()  # Last entry is oldest (sorted by timestamp desc)
            oldest["path"].unlink(missing_ok=True)
            removed += 1
            debug_log(f"Cache evicted (max entries): {oldest['client']}/{oldest['service']}")

        # Remove oldest entries if over size limit
        total_size = sum(e["size"] for e in entries)
        while total_size > self.max_size_bytes and entries:
            oldest = entries.pop()
            total_size -= oldest["size"]
            oldest["path"].unlink(missing_ok=True)
            removed += 1
            debug_log(f"Cache evicted (max size): {oldest['client']}/{oldest['service']}")

        return removed

    def _get_sorted_entries(self) -> List[Dict[str, Any]]:
        """Get all cache entries sorted by timestamp (newest first)."""
        entries = []
        now = time.time()

        for path in self.cache_dir.glob("*.json"):
            try:
                stat = path.stat()
                with open(path) as f:
                    data = json.load(f)

                entries.append({
                    "path": path,
                    "client": data.get("client", ""),
                    "service": data.get("service", ""),
                    "timestamp": data.get("timestamp", 0),
                    "ttl": data.get("ttl", self.default_ttl),
                    "age": now - data.get("timestamp", 0),
                    "size": stat.st_size,
                })
            except (json.JSONDecodeError, KeyError, OSError):
                # Corrupt or inaccessible entry, try to remove it
                path.unlink(missing_ok=True)

        # Sort by timestamp descending (newest first)
        entries.sort(key=lambda e: e["timestamp"], reverse=True)
        return entries

    def stats(self) -> Dict[str, Any]:
        """Get cache statistics.

        Returns:
            Dictionary with cache statistics:
                - entries: Number of cache entries
                - expired: Number of expired entries
                - size_bytes: Total size in bytes
                - max_entries: Maximum entries allowed
                - max_size_bytes: Maximum size allowed
                - location: Cache directory path
                - details: List of entry details
        """
        entries = []
        total_size = 0
        expired = 0
        now = time.time()

        for path in self.cache_dir.glob("*.json"):
            try:
                stat = path.stat()
                total_size += stat.st_size

                with open(path) as f:
                    entry = json.load(f)

                age = now - entry["timestamp"]
                is_expired = age > entry["ttl"]
                if is_expired:
                    expired += 1

                entries.append({
                    "client": entry.get("client"),
                    "service": entry.get("service"),
                    "age": int(age),
                    "ttl": entry.get("ttl"),
                    "items": len(entry.get("data", [])),
                    "expired": is_expired,
                })
            except (json.JSONDecodeError, KeyError):
                continue

        return {
            "entries": len(entries),
            "expired": expired,
            "size_bytes": total_size,
            "max_entries": self.max_entries,
            "max_size_bytes": self.max_size_bytes,
            "location": str(self.cache_dir),
            "details": entries,
        }


# Global cache instance
_cache: Optional[QueryCache] = None


def get_cache(ttl: Optional[int] = None) -> QueryCache:
    """Get or create global cache instance.

    This function provides a singleton-like access to the cache.
    The first call creates the cache instance, subsequent calls
    return the same instance.

    Args:
        ttl: Time-to-live in seconds for new cache. Only used if
             cache hasn't been created yet.

    Returns:
        The global QueryCache instance.

    Example:
        >>> cache = get_cache()
        >>> cache.get("acme", "domains")
    """
    global _cache
    if _cache is None:
        _cache = QueryCache(default_ttl=ttl or DEFAULT_TTL)
    return _cache


def init_cache(ttl: int = DEFAULT_TTL) -> QueryCache:
    """Initialize global cache with custom TTL.

    Unlike get_cache(), this always creates a new cache instance,
    replacing any existing one.

    Args:
        ttl: Time-to-live in seconds for cache entries.

    Returns:
        The new QueryCache instance.
    """
    global _cache
    _cache = QueryCache(default_ttl=ttl)
    return _cache
