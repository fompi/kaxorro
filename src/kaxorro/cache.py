"""Query result caching with TTL."""

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .debug import debug_log

CACHE_DIR = Path.home() / ".kaxorro" / "cache"
DEFAULT_TTL = 300  # 5 minutes


class QueryCache:
    """Cache for query results with TTL."""

    def __init__(self, cache_dir: Optional[Path] = None, default_ttl: int = DEFAULT_TTL):
        self.cache_dir = cache_dir or CACHE_DIR
        self.default_ttl = default_ttl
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
        """Get data from cache if not expired."""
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
        """Store data in cache."""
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

    def invalidate(self, client: Optional[str] = None, service: Optional[str] = None) -> int:
        """Invalidate cache entries. Returns number of entries removed."""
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
        """Clear all cache entries."""
        return self.invalidate()

    def stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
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
            "location": str(self.cache_dir),
            "details": entries,
        }


# Global cache instance
_cache: Optional[QueryCache] = None


def get_cache(ttl: Optional[int] = None) -> QueryCache:
    """Get or create global cache instance."""
    global _cache
    if _cache is None:
        _cache = QueryCache(default_ttl=ttl or DEFAULT_TTL)
    return _cache


def init_cache(ttl: int = DEFAULT_TTL) -> QueryCache:
    """Initialize global cache with custom TTL."""
    global _cache
    _cache = QueryCache(default_ttl=ttl)
    return _cache
