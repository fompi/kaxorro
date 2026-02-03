"""Tests for AWS Route53 provider."""

import pytest
from unittest.mock import MagicMock, patch


class TestAWSRoute53ProviderWithBoto3:
    """Tests for AWSRoute53Provider with boto3 mocked."""

    @pytest.fixture
    def mock_boto_client(self):
        """Create a mock boto3 client."""
        mock = MagicMock()
        return mock

    @pytest.fixture
    def provider_with_mock(self, mock_boto_client):
        """Create provider with mocked boto3."""
        with patch.dict("sys.modules", {"boto3": MagicMock(), "botocore": MagicMock()}):
            with patch("kaxorro.providers.aws_route53.HAS_BOTO3", True):
                with patch("kaxorro.providers.aws_route53.boto3") as mock_boto:
                    mock_boto.client.return_value = mock_boto_client

                    from kaxorro.providers.aws_route53 import AWSRoute53Provider
                    provider = AWSRoute53Provider({
                        "access_key_id": "test_key",
                        "secret_access_key": "test_secret",
                        "region": "us-east-1",
                    }, test_mode=True)
                    provider._client = mock_boto_client
                    yield provider, mock_boto_client

    def test_test_connection_success(self, provider_with_mock):
        """Test successful connection test."""
        provider, mock_client = provider_with_mock
        mock_client.list_hosted_zones.return_value = {"HostedZones": []}

        result = provider.test_connection()
        assert result is True
        mock_client.list_hosted_zones.assert_called_once_with(MaxItems="1")

    def test_test_connection_failure(self, provider_with_mock):
        """Test failed connection test."""
        from botocore.exceptions import ClientError
        provider, mock_client = provider_with_mock
        mock_client.list_hosted_zones.side_effect = ClientError(
            {"Error": {"Code": "InvalidClientTokenId", "Message": "Invalid token"}},
            "ListHostedZones"
        )

        result = provider.test_connection()
        assert result is False

    def test_get_domains(self, provider_with_mock):
        """Test getting domains/hosted zones."""
        provider, mock_client = provider_with_mock

        # Mock paginator
        mock_paginator = MagicMock()
        mock_paginator.paginate.return_value = [
            {
                "HostedZones": [
                    {
                        "Id": "/hostedzone/Z123ABC",
                        "Name": "example.com.",
                        "Config": {"PrivateZone": False},
                        "ResourceRecordSetCount": 10,
                    },
                    {
                        "Id": "/hostedzone/Z456DEF",
                        "Name": "private.local.",
                        "Config": {"PrivateZone": True},
                        "ResourceRecordSetCount": 5,
                    },
                ]
            }
        ]
        mock_client.get_paginator.return_value = mock_paginator

        # Mock get_hosted_zone for nameservers
        mock_client.get_hosted_zone.return_value = {
            "DelegationSet": {"NameServers": ["ns1.aws.com", "ns2.aws.com"]}
        }

        domains = provider.get_domains()

        assert len(domains) == 2
        assert domains[0]["name"] == "example.com"
        assert domains[0]["id"] == "Z123ABC"
        assert domains[0]["status"] == "active"
        assert domains[0]["provider"] == "aws-route53"
        assert domains[1]["name"] == "private.local"
        assert domains[1]["status"] == "private"

    def test_get_domains_auth_error(self, provider_with_mock):
        """Test authentication error when getting domains."""
        from botocore.exceptions import ClientError
        from kaxorro.exceptions import AuthenticationError
        provider, mock_client = provider_with_mock

        mock_paginator = MagicMock()
        mock_paginator.paginate.side_effect = ClientError(
            {"Error": {"Code": "AccessDenied", "Message": "Access denied"}},
            "ListHostedZones"
        )
        mock_client.get_paginator.return_value = mock_paginator

        with pytest.raises(AuthenticationError):
            provider.get_domains()

    def test_get_domains_api_error(self, provider_with_mock):
        """Test API error when getting domains."""
        from botocore.exceptions import ClientError
        from kaxorro.exceptions import APIError
        provider, mock_client = provider_with_mock

        mock_paginator = MagicMock()
        mock_paginator.paginate.side_effect = ClientError(
            {"Error": {"Code": "ServiceError", "Message": "Service unavailable"}},
            "ListHostedZones"
        )
        mock_client.get_paginator.return_value = mock_paginator

        with pytest.raises(APIError):
            provider.get_domains()

    def test_get_hosts_single_domain(self, provider_with_mock):
        """Test getting hosts for a single domain."""
        provider, mock_client = provider_with_mock

        # Mock list_hosted_zones_by_name for zone lookup
        mock_client.list_hosted_zones_by_name.return_value = {
            "HostedZones": [{"Id": "/hostedzone/Z123ABC", "Name": "example.com."}]
        }

        # Mock paginator for records
        mock_paginator = MagicMock()
        mock_paginator.paginate.return_value = [
            {
                "ResourceRecordSets": [
                    {
                        "Name": "example.com.",
                        "Type": "A",
                        "TTL": 300,
                        "ResourceRecords": [{"Value": "1.2.3.4"}],
                    },
                    {
                        "Name": "www.example.com.",
                        "Type": "CNAME",
                        "TTL": 3600,
                        "ResourceRecords": [{"Value": "example.com"}],
                    },
                    {
                        "Name": "cdn.example.com.",
                        "Type": "A",
                        "AliasTarget": {"DNSName": "d123.cloudfront.net."},
                    },
                ]
            }
        ]
        mock_client.get_paginator.return_value = mock_paginator

        hosts = provider.get_hosts("example.com")

        assert len(hosts) == 3
        assert hosts[0]["name"] == "example.com"
        assert hosts[0]["type"] == "A"
        assert hosts[0]["content"] == "1.2.3.4"
        assert hosts[2]["content"] == "ALIAS d123.cloudfront.net"

    def test_get_hosts_zone_not_found(self, provider_with_mock):
        """Test getting hosts for non-existent zone."""
        from kaxorro.exceptions import APIError
        provider, mock_client = provider_with_mock

        mock_client.list_hosted_zones_by_name.return_value = {"HostedZones": []}

        with pytest.raises(APIError) as exc_info:
            provider.get_hosts("nonexistent.com")
        assert "not found" in str(exc_info.value).lower()

    def test_get_hosts_all_domains(self, provider_with_mock):
        """Test getting hosts from all domains."""
        provider, mock_client = provider_with_mock

        # Mock paginator for zones
        zones_paginator = MagicMock()
        zones_paginator.paginate.return_value = [
            {
                "HostedZones": [
                    {"Id": "/hostedzone/Z1", "Name": "example.com.", "Config": {}, "ResourceRecordSetCount": 2},
                ]
            }
        ]

        # Mock paginator for records
        records_paginator = MagicMock()
        records_paginator.paginate.return_value = [
            {
                "ResourceRecordSets": [
                    {"Name": "example.com.", "Type": "NS", "TTL": 300, "ResourceRecords": [{"Value": "ns.aws.com"}]},
                    {"Name": "example.com.", "Type": "SOA", "TTL": 300, "ResourceRecords": [{"Value": "soa"}]},
                    {"Name": "test.example.com.", "Type": "A", "TTL": 300, "ResourceRecords": [{"Value": "1.1.1.1"}]},
                ]
            }
        ]

        def get_paginator(name):
            if name == "list_hosted_zones":
                return zones_paginator
            return records_paginator

        mock_client.get_paginator.side_effect = get_paginator
        mock_client.get_hosted_zone.return_value = {"DelegationSet": {"NameServers": []}}

        hosts = provider.get_hosts()

        # Should skip NS and SOA at apex
        assert len(hosts) == 1
        assert hosts[0]["name"] == "test.example.com"

    def test_close(self, provider_with_mock):
        """Test closing the provider."""
        provider, _ = provider_with_mock
        provider.close()  # Should not raise


class TestAWSRoute53ProviderNoBoto3:
    """Tests for AWSRoute53Provider when boto3 is not installed."""

    def test_init_without_boto3(self):
        """Test that provider raises error when boto3 not installed."""
        with patch("kaxorro.providers.aws_route53.HAS_BOTO3", False):
            # Need to reload the module to pick up the patched value
            from importlib import reload
            import kaxorro.providers.aws_route53 as aws_module
            reload(aws_module)

            if not aws_module.HAS_BOTO3:
                with pytest.raises(RuntimeError) as exc_info:
                    aws_module.AWSRoute53Provider({
                        "access_key_id": "test",
                        "secret_access_key": "test",
                    })
                assert "boto3" in str(exc_info.value).lower()
