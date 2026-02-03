"""Tests for cache module."""

import json
import time
import pytest
from pathlib import Path
from unittest.mock import patch

from kaxorro.cache import QueryCache, get_cache, init_cache, _cache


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

    def test_cache_corrupt_json_decode_error(self, temp_cache_dir):
        """Test handling of corrupt cache file with JSONDecodeError during get()."""
        cache = QueryCache(cache_dir=temp_cache_dir)

        # Set valid data first to get the correct key
        cache.set("client", "domains", [{"name": "test"}])

        # Find the cache file and corrupt it
        cache_files = list(temp_cache_dir.glob("*.json"))
        assert len(cache_files) == 1
        cache_files[0].write_text("not valid json{{{")

        # Should handle gracefully and return None
        result = cache.get("client", "domains")
        assert result is None

        # Corrupt file should be removed
        assert not cache_files[0].exists()

    def test_cache_corrupt_key_error(self, temp_cache_dir):
        """Test handling of cache file with missing keys (KeyError)."""
        cache = QueryCache(cache_dir=temp_cache_dir)

        # Set valid data first
        cache.set("client", "domains", [{"name": "test"}])

        # Find and corrupt the cache file with missing keys
        cache_files = list(temp_cache_dir.glob("*.json"))
        assert len(cache_files) == 1
        cache_files[0].write_text('{"data": []}')  # Missing timestamp, ttl

        result = cache.get("client", "domains")
        assert result is None

    def test_cache_corrupt_type_error(self, temp_cache_dir):
        """Test handling of cache file with wrong types (TypeError)."""
        cache = QueryCache(cache_dir=temp_cache_dir)

        # Set valid data first
        cache.set("client", "domains", [{"name": "test"}])

        # Find and corrupt the cache file with wrong type for timestamp
        cache_files = list(temp_cache_dir.glob("*.json"))
        assert len(cache_files) == 1
        cache_files[0].write_text('{"timestamp": "not_a_number", "ttl": 300, "data": []}')

        result = cache.get("client", "domains")
        assert result is None

    def test_cache_invalidate_by_service(self, temp_cache_dir):
        """Test invalidating cache by service."""
        cache = QueryCache(cache_dir=temp_cache_dir)

        cache.set("client1", "domains", [{"name": "a"}])
        cache.set("client1", "vms", [{"name": "b"}])
        cache.set("client2", "domains", [{"name": "c"}])

        count = cache.invalidate(service="domains")
        assert count == 2

        assert cache.get("client1", "domains") is None
        assert cache.get("client2", "domains") is None
        assert cache.get("client1", "vms") is not None

    def test_cache_invalidate_removes_corrupt_entries(self, temp_cache_dir):
        """Test that invalidate() removes corrupt entries."""
        cache = QueryCache(cache_dir=temp_cache_dir)

        # Create a corrupt file manually
        corrupt_file = temp_cache_dir / "corrupt_entry.json"
        corrupt_file.write_text("not valid json{{{")

        # Invalidate should count and remove the corrupt entry
        count = cache.invalidate()
        assert count == 1
        assert not corrupt_file.exists()

    def test_cache_enforce_limits_expired(self, temp_cache_dir):
        """Test that expired entries are evicted during enforce_limits."""
        cache = QueryCache(cache_dir=temp_cache_dir, default_ttl=1)

        # Set entries that will expire
        cache.set("client1", "domains", [{"name": "a"}])
        cache.set("client2", "domains", [{"name": "b"}])

        # Wait for expiration
        time.sleep(1.5)

        # Add a new entry to trigger enforce_limits
        cache.set("client3", "domains", [{"name": "c"}], ttl=300)

        # Expired entries should have been removed
        assert cache.get("client1", "domains") is None
        assert cache.get("client2", "domains") is None
        assert cache.get("client3", "domains") is not None

    def test_cache_enforce_limits_max_entries(self, temp_cache_dir):
        """Test that oldest entries are evicted when max_entries is exceeded."""
        cache = QueryCache(cache_dir=temp_cache_dir, max_entries=3)

        # Add entries with slight delays to ensure different timestamps
        for i in range(5):
            cache.set(f"client{i}", "domains", [{"name": f"data{i}"}])
            time.sleep(0.1)

        # Only the 3 most recent entries should remain
        entries = list(temp_cache_dir.glob("*.json"))
        assert len(entries) <= 3

    def test_cache_enforce_limits_max_size(self, temp_cache_dir):
        """Test that entries are evicted when max_size is exceeded."""
        # Create cache with very small max size (1KB)
        cache = QueryCache(cache_dir=temp_cache_dir, max_size_mb=0.001)

        # Add large entries
        large_data = [{"name": f"data{i}", "value": "x" * 500} for i in range(10)]
        cache.set("client1", "domains", large_data)

        # Add another large entry to trigger size limit
        cache.set("client2", "domains", large_data)

        # Some entries should have been evicted to stay under size limit
        total_size = sum(f.stat().st_size for f in temp_cache_dir.glob("*.json"))
        # Allow some margin for the limit check
        assert total_size < 2000  # Should be around 1KB or less

    def test_cache_get_sorted_entries_corrupt(self, temp_cache_dir):
        """Test that _get_sorted_entries handles corrupt entries."""
        cache = QueryCache(cache_dir=temp_cache_dir)

        # Add valid entry
        cache.set("valid", "domains", [{"name": "valid"}])

        # Add corrupt entry
        corrupt_file = temp_cache_dir / "corrupt.json"
        corrupt_file.write_text("not valid json{{{")

        # _get_sorted_entries should remove corrupt entry and return valid ones
        entries = cache._get_sorted_entries()

        # Corrupt file should be removed
        assert not corrupt_file.exists()
        # Valid entry should remain
        assert len(entries) == 1
        assert entries[0]["client"] == "valid"

    def test_cache_stats_with_expired(self, temp_cache_dir):
        """Test stats() reports expired entries correctly."""
        cache = QueryCache(cache_dir=temp_cache_dir, default_ttl=1)

        cache.set("client1", "domains", [{"name": "a"}])

        # Wait for expiration
        time.sleep(1.5)

        stats = cache.stats()
        assert stats["expired"] == 1
        assert stats["entries"] == 1

    def test_cache_stats_skips_corrupt(self, temp_cache_dir):
        """Test stats() skips corrupt entries without crashing."""
        cache = QueryCache(cache_dir=temp_cache_dir)

        # Add valid entry
        cache.set("client", "domains", [{"name": "test"}])

        # Add corrupt entry
        corrupt_file = temp_cache_dir / "corrupt.json"
        corrupt_file.write_text("not valid json{{{")

        stats = cache.stats()
        # Should count only valid entry
        assert stats["entries"] == 1


class TestCacheGlobals:
    """Tests for global cache functions."""

    def test_get_cache_creates_instance(self):
        """Test get_cache creates a new instance if none exists."""
        import kaxorro.cache as cache_module

        # Reset global cache
        cache_module._cache = None

        cache = get_cache()
        assert cache is not None
        assert isinstance(cache, QueryCache)

    def test_get_cache_returns_same_instance(self):
        """Test get_cache returns the same instance on subsequent calls."""
        import kaxorro.cache as cache_module

        # Reset and create
        cache_module._cache = None
        cache1 = get_cache()
        cache2 = get_cache()

        assert cache1 is cache2

    def test_get_cache_with_custom_ttl(self):
        """Test get_cache with custom TTL only affects first creation."""
        import kaxorro.cache as cache_module

        # Reset global cache
        cache_module._cache = None

        cache = get_cache(ttl=600)
        assert cache.default_ttl == 600

    def test_init_cache_creates_new_instance(self):
        """Test init_cache always creates a new instance."""
        import kaxorro.cache as cache_module

        cache1 = init_cache(ttl=100)
        cache2 = init_cache(ttl=200)

        # init_cache should create new instances
        assert cache1.default_ttl == 100
        assert cache2.default_ttl == 200
        # The global should now point to cache2
        assert cache_module._cache is cache2
