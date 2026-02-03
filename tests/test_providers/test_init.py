"""Tests for providers module initialization."""

import pytest
from unittest.mock import patch, MagicMock

from kaxorro.providers import (
    PROVIDER_CLASSES,
    get_provider_class,
    create_provider,
)
from kaxorro.providers.base import BaseProvider


class TestProviderClasses:
    """Tests for PROVIDER_CLASSES registry."""

    def test_contains_core_providers(self):
        assert "cloudflare" in PROVIDER_CLASSES
        assert "hetzner-cloud" in PROVIDER_CLASSES
        assert "hetzner-robot" in PROVIDER_CLASSES
        assert "xcp-ng" in PROVIDER_CLASSES

    def test_all_are_base_provider_subclass(self):
        for pid, cls in PROVIDER_CLASSES.items():
            assert issubclass(cls, BaseProvider), f"{pid} is not a BaseProvider subclass"


class TestGetProviderClass:
    """Tests for get_provider_class function."""

    def test_get_cloudflare(self):
        cls = get_provider_class("cloudflare")
        assert cls.PROVIDER_ID == "cloudflare"

    def test_get_hetzner_cloud(self):
        cls = get_provider_class("hetzner-cloud")
        assert cls.PROVIDER_ID == "hetzner-cloud"

    def test_get_multi_instance_provider(self):
        cls = get_provider_class("xcp-ng:myserver")
        assert cls.PROVIDER_ID == "xcp-ng"

    def test_unknown_provider_raises(self):
        with pytest.raises(KeyError, match="Unknown provider"):
            get_provider_class("nonexistent")

    def test_unknown_provider_lists_available(self):
        try:
            get_provider_class("nonexistent")
        except KeyError as e:
            assert "cloudflare" in str(e)


class TestCreateProvider:
    """Tests for create_provider function."""

    def test_create_simple_provider(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = create_provider("cloudflare", {"api_token": "test"})
                assert provider.PROVIDER_ID == "cloudflare"
                assert provider.credentials["api_token"] == "test"

    def test_create_provider_test_mode(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = create_provider("cloudflare", {"api_token": "test"}, test_mode=True)
                assert provider.test_mode is True

    def test_create_multi_instance_provider(self):
        with patch("kaxorro.providers.base.get_logger"):
            with patch("kaxorro.providers.base.get_rate_limiter"):
                provider = create_provider(
                    "xcp-ng:datacenter1",
                    {"url": "https://xen.local", "password": "test"}
                )
                assert provider.PROVIDER_ID == "xcp-ng"
                assert provider.credentials.get("_instance_name") == "datacenter1"

    def test_create_unknown_provider_raises(self):
        with pytest.raises(KeyError):
            create_provider("nonexistent", {})


class TestAWSProviderOptional:
    """Tests for optional AWS provider."""

    def test_aws_provider_availability(self):
        """Test AWS provider availability.

        AWS provider is available if boto3 was importable when the providers
        module was first loaded. This test just verifies the current state.
        """
        # Just verify the provider state is consistent
        if "aws-route53" in PROVIDER_CLASSES:
            # Provider is available, verify we can get the class
            cls = get_provider_class("aws-route53")
            assert cls is not None
        else:
            # Provider not available, verify it raises on access
            with pytest.raises(KeyError):
                get_provider_class("aws-route53")
