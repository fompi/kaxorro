"""AWS Route53 provider implementation."""

from typing import Any, Dict, List, Optional

from ..debug import debug_log, debug_request, debug_response
from ..exceptions import APIError, AuthenticationError
from .base import BaseProvider

# Optional boto3 support
try:
    import boto3
    from botocore.config import Config as BotoConfig
    from botocore.exceptions import ClientError, NoCredentialsError, EndpointConnectionError

    HAS_BOTO3 = True
except ImportError:
    HAS_BOTO3 = False


class AWSRoute53Provider(BaseProvider):
    """AWS Route53 API provider."""

    PROVIDER_ID = "aws-route53"
    PROVIDER_NAME = "AWS Route53"

    def __init__(self, credentials: Dict[str, str], test_mode: bool = False):
        super().__init__(credentials, test_mode)

        if not HAS_BOTO3:
            raise RuntimeError(
                "boto3 not installed. Install with: pip install kaxorro[aws]"
            )

        # Configure boto3 with timeout
        config = BotoConfig(
            connect_timeout=self._timeout,
            read_timeout=self._timeout,
            retries={"max_attempts": 0},  # We handle retries ourselves
        )

        self._client = boto3.client(
            "route53",
            aws_access_key_id=credentials.get("access_key_id"),
            aws_secret_access_key=credentials.get("secret_access_key"),
            region_name=credentials.get("region", "us-east-1"),
            config=config,
        )

    def test_connection(self) -> bool:
        """Test if credentials are valid."""
        debug_request("GET", "route53:ListHostedZones")
        try:
            response = self._client.list_hosted_zones(MaxItems="1")
            debug_response(200, {"zones": len(response.get("HostedZones", []))})
            return True
        except (ClientError, NoCredentialsError, EndpointConnectionError) as e:
            debug_response(401, {"error": str(e)})
            return False

    def get_domains(self) -> List[Dict[str, Any]]:
        """Get list of hosted zones."""
        debug_request("GET", "route53:ListHostedZones (paginated)")

        zones = []
        paginator = self._client.get_paginator("list_hosted_zones")

        try:
            for page in paginator.paginate():
                for zone in page.get("HostedZones", []):
                    zone_id = zone["Id"].replace("/hostedzone/", "")

                    # Get nameservers (requires additional call)
                    name_servers = []
                    try:
                        ns_response = self._client.get_hosted_zone(Id=zone["Id"])
                        delegation = ns_response.get("DelegationSet", {})
                        name_servers = delegation.get("NameServers", [])
                    except ClientError:
                        pass

                    zones.append({
                        "id": zone_id,
                        "name": zone["Name"].rstrip("."),
                        "status": "private" if zone.get("Config", {}).get("PrivateZone") else "active",
                        "paused": False,
                        "name_servers": name_servers,
                        "created_on": "",  # Route53 doesn't provide this
                        "record_count": zone.get("ResourceRecordSetCount", 0),
                        "provider": self.PROVIDER_ID,
                    })

            debug_response(200, {"zones": len(zones)})
            return zones

        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "Unknown")
            error_msg = e.response.get("Error", {}).get("Message", str(e))

            if error_code in ("InvalidClientTokenId", "SignatureDoesNotMatch", "AccessDenied"):
                raise AuthenticationError(f"AWS authentication failed: {error_msg}")

            raise APIError(f"AWS Route53 error: {error_msg}")

    def _get_zone_id(self, domain: str) -> Optional[str]:
        """Get zone ID by domain name."""
        # Add trailing dot if not present
        domain_with_dot = domain if domain.endswith(".") else f"{domain}."

        try:
            response = self._client.list_hosted_zones_by_name(
                DNSName=domain_with_dot,
                MaxItems="1"
            )

            for zone in response.get("HostedZones", []):
                if zone["Name"] == domain_with_dot:
                    return zone["Id"]

            return None

        except ClientError:
            return None

    def get_hosts(self, domain: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get DNS records."""
        debug_request("GET", f"route53:ListResourceRecordSets (domain={domain})")

        # Get zones to query
        if domain:
            zone_id = self._get_zone_id(domain)
            if not zone_id:
                raise APIError(f"Zone '{domain}' not found in Route53")
            zones = [(zone_id, domain)]
        else:
            all_zones = self.get_domains()
            zones = [(z["id"], z["name"]) for z in all_zones]

        all_records = []

        try:
            for zone_id, zone_name in zones:
                paginator = self._client.get_paginator("list_resource_record_sets")

                for page in paginator.paginate(HostedZoneId=zone_id):
                    for record in page.get("ResourceRecordSets", []):
                        record_type = record["Type"]
                        record_name = record["Name"].rstrip(".")

                        # Skip NS and SOA at apex (infrastructure records)
                        if record_type in ("NS", "SOA") and record_name == zone_name:
                            continue

                        # Extract values
                        values = []
                        if "ResourceRecords" in record:
                            values = [r["Value"] for r in record["ResourceRecords"]]
                        elif "AliasTarget" in record:
                            alias = record["AliasTarget"]
                            values = [f"ALIAS {alias['DNSName'].rstrip('.')}"]

                        content = "; ".join(values) if values else ""

                        all_records.append({
                            "id": f"{zone_id}:{record_name}:{record_type}",
                            "type": record_type,
                            "name": record_name,
                            "content": content,
                            "ttl": record.get("TTL", 0),
                            "proxied": False,  # AWS doesn't have proxy
                            "comment": "",  # AWS doesn't store comments
                            "provider": self.PROVIDER_ID,
                        })

            debug_response(200, {"records": len(all_records)})
            return all_records

        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "Unknown")
            error_msg = e.response.get("Error", {}).get("Message", str(e))

            if error_code in ("InvalidClientTokenId", "SignatureDoesNotMatch", "AccessDenied"):
                raise AuthenticationError(f"AWS authentication failed: {error_msg}")

            raise APIError(f"AWS Route53 error: {error_msg}")

    def close(self) -> None:
        """Cleanup (boto3 handles connections automatically)."""
        pass
