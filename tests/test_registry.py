"""Tests for provider and service registry."""

import pytest

from kaxorro.registry import (
    PROVIDERS,
    SERVICES,
    get_provider,
    get_service,
    providers_for_service,
    services_for_provider,
    list_providers,
    list_services,
    is_multi_instance,
    get_base_provider_id,
    get_instance_name,
    make_provider_id,
)


class TestProviders:
    """Tests for provider registry."""

    def test_get_provider_exists(self):
        provider = get_provider("cloudflare")
        assert provider["name"] == "Cloudflare"
        assert "domains" in provider["services"]

    def test_get_provider_not_found(self):
        with pytest.raises(KeyError, match="Unknown provider"):
            get_provider("nonexistent")

    def test_all_providers_have_required_fields(self):
        required = ["name", "services", "credentials", "credential_prompts"]
        for provider_id, provider in PROVIDERS.items():
            for field in required:
                assert field in provider, f"{provider_id} missing {field}"

    def test_providers_have_help_url(self):
        for provider_id, provider in PROVIDERS.items():
            assert "help_url" in provider, f"{provider_id} missing help_url"


class TestServices:
    """Tests for service registry."""

    def test_get_service_exists(self):
        service = get_service("domains")
        assert service["name"] == "Domains"
        assert "default_columns" in service

    def test_get_service_not_found(self):
        with pytest.raises(KeyError, match="Unknown service"):
            get_service("nonexistent")

    def test_all_services_have_required_fields(self):
        required = ["name", "description", "default_columns", "all_columns", "simple_field"]
        for service_id, service in SERVICES.items():
            for field in required:
                assert field in service, f"{service_id} missing {field}"


class TestProviderServiceMapping:
    """Tests for provider-service relationships."""

    def test_providers_for_service_domains(self):
        providers = providers_for_service("domains")
        assert "cloudflare" in providers
        assert "aws-route53" in providers
        assert "hetzner-cloud" not in providers

    def test_providers_for_service_vms(self):
        providers = providers_for_service("vms")
        assert "hetzner-cloud" in providers
        assert "xcp-ng" in providers
        assert "cloudflare" not in providers

    def test_services_for_provider_cloudflare(self):
        services = services_for_provider("cloudflare")
        assert "domains" in services
        assert "hosts" in services
        assert "vms" not in services

    def test_services_for_provider_xcp_ng(self):
        services = services_for_provider("xcp-ng")
        assert "vms" in services
        assert "pcs" in services
        assert "domains" not in services


class TestListFunctions:
    """Tests for list functions."""

    def test_list_providers(self):
        providers = list_providers()
        assert len(providers) > 0
        assert all("id" in p for p in providers)
        assert all("name" in p for p in providers)

    def test_list_services(self):
        services = list_services()
        assert len(services) > 0
        assert all("id" in s for s in services)
        assert all("providers" in s for s in services)


class TestMultiInstance:
    """Tests for multi-instance provider support."""

    def test_is_multi_instance_true(self):
        assert is_multi_instance("xcp-ng") is True

    def test_is_multi_instance_false(self):
        assert is_multi_instance("cloudflare") is False

    def test_is_multi_instance_with_instance_name(self):
        assert is_multi_instance("xcp-ng:myserver") is True

    def test_get_base_provider_id_simple(self):
        assert get_base_provider_id("cloudflare") == "cloudflare"

    def test_get_base_provider_id_with_instance(self):
        assert get_base_provider_id("xcp-ng:myserver") == "xcp-ng"

    def test_get_instance_name_simple(self):
        assert get_instance_name("cloudflare") == ""

    def test_get_instance_name_with_instance(self):
        assert get_instance_name("xcp-ng:myserver") == "myserver"

    def test_make_provider_id_simple(self):
        assert make_provider_id("cloudflare") == "cloudflare"

    def test_make_provider_id_with_instance(self):
        assert make_provider_id("xcp-ng", "server1") == "xcp-ng:server1"
