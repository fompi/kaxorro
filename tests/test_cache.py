"""Tests for cache module."""

import json
import time
import pytest
from pathlib import Path

from kaxorro.cache import QueryCache


class TestQueryCache:
    """Tests for QueryCache class."""

    def test_cache_miss(self, temp_cache_dir):
        """Test cache miss returns None."""
        cache = QueryCache(cache_dir=temp_cache_dir)
        result = cache.get("client", "domains")

        assert result is None

    def test_cache_set_and_get(self, temp_cache_dir):
        """Test setting and getting cached data."""
        cache = QueryCache(cache_dir=temp_cache_dir)
        data = [{"name": "example.com"}, {"name": "test.com"}]

        cache.set("client", "domains", data)
        result = cache.get("client", "domains")

        assert result == data

    def test_cache_with_kwargs(self, temp_cache_dir):
        """Test caching with additional kwargs."""
        cache = QueryCache(cache_dir=temp_cache_dir)
        data1 = [{"name": "a.example.com"}]
        data2 = [{"name": "b.example.com"}]

        cache.set("client", "hosts", data1, domain="example.com")
        cache.set("client", "hosts", data2, domain="test.com")

        result1 = cache.get("client", "hosts", domain="example.com")
        result2 = cache.get("client", "hosts", domain="test.com")

        assert result1 == data1
        assert result2 == data2

    def test_cache_expiration(self, temp_cache_dir):
        """Test cache expiration."""
        cache = QueryCache(cache_dir=temp_cache_dir, default_ttl=1)
        data = [{"name": "test"}]

        cache.set("client", "domains", data)
        assert cache.get("client", "domains") == data

        # Wait for expiration
        time.sleep(1.5)
        assert cache.get("client", "domains") is None

    def test_cache_custom_ttl(self, temp_cache_dir):
        """Test cache with custom TTL."""
        cache = QueryCache(cache_dir=temp_cache_dir, default_ttl=10)
        data = [{"name": "test"}]

        cache.set("client", "domains", data, ttl=1)

        # Wait for custom TTL expiration
        time.sleep(1.5)
        assert cache.get("client", "domains") is None

    def test_cache_invalidate_all(self, temp_cache_dir):
        """Test invalidating all cache entries."""
        cache = QueryCache(cache_dir=temp_cache_dir)

        cache.set("client1", "domains", [{"name": "a"}])
        cache.set("client2", "domains", [{"name": "b"}])

        count = cache.invalidate()
        assert count == 2

        assert cache.get("client1", "domains") is None
        assert cache.get("client2", "domains") is None

    def test_cache_invalidate_by_client(self, temp_cache_dir):
        """Test invalidating cache by client."""
        cache = QueryCache(cache_dir=temp_cache_dir)

        cache.set("client1", "domains", [{"name": "a"}])
        cache.set("client2", "domains", [{"name": "b"}])

        count = cache.invalidate(client="client1")
        assert count == 1

        assert cache.get("client1", "domains") is None
        assert cache.get("client2", "domains") is not None

    def test_cache_stats(self, temp_cache_dir):
        """Test cache statistics."""
        cache = QueryCache(cache_dir=temp_cache_dir)

        cache.set("client", "domains", [{"name": "test"}])
        cache.set("client", "vms", [{"name": "vm1"}])

        stats = cache.stats()

        assert stats["entries"] == 2
        assert stats["size_bytes"] > 0
        assert str(temp_cache_dir) in stats["location"]

    def test_cache_corrupt_file(self, temp_cache_dir):
        """Test handling of corrupt cache file."""
        cache = QueryCache(cache_dir=temp_cache_dir)

        # Create corrupt cache file
        corrupt_file = temp_cache_dir / "corrupt.json"
        corrupt_file.write_text("not valid json{{{")

        # Should handle gracefully
        result = cache.get("any", "service")
        assert result is None

    def test_cache_clear(self, temp_cache_dir):
        """Test clearing all cache."""
        cache = QueryCache(cache_dir=temp_cache_dir)

        cache.set("c1", "s1", [{"data": 1}])
        cache.set("c2", "s2", [{"data": 2}])

        cleared = cache.clear()
        assert cleared == 2

        # Cache directory should be empty
        assert list(temp_cache_dir.glob("*.json")) == []
