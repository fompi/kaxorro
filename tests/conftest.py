"""Pytest fixtures for kaxorro tests."""

import pytest
from pathlib import Path
from tempfile import NamedTemporaryFile
import yaml


@pytest.fixture
def temp_config():
    """Create a temporary config file."""
    with NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        yaml.dump({"clients": {}, "aliases": {}}, f)
        path = Path(f.name)
    yield path
    path.unlink(missing_ok=True)


@pytest.fixture
def sample_config(temp_config):
    """Config with sample data."""
    data = {
        "clients": {
            "test-client": {
                "providers": {
                    "cloudflare": {"api_token": "test_token_123"},
                },
                "use": {"domains": ["cloudflare"]},
            },
            "another-client": {
                "providers": {
                    "hetzner-cloud": {"token": "hcloud_token_456"},
                },
                "use": {"vms": ["hetzner-cloud"]},
            },
        },
        "aliases": {
            "tc": "test-client",
        },
    }
    with open(temp_config, "w") as f:
        yaml.dump(data, f)
    return temp_config


@pytest.fixture
def temp_cache_dir(tmp_path):
    """Create a temporary cache directory."""
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    return cache_dir
