"""Kaxorro - Multi-provider infrastructure query tool.

Kaxorro is a CLI tool for querying infrastructure data from multiple
cloud providers. It supports aggregating results from different sources
into a unified view.

Supported providers:
    - Cloudflare (domains, hosts)
    - Hetzner Cloud (vms)
    - Hetzner Robot (pcs)
    - AWS Route53 (domains, hosts)
    - XCP-ng/Xen (vms, pcs)

Example:
    >>> from kaxorro.config import Config
    >>> from kaxorro.services import query_service
    >>> config = Config()
    >>> client = config.get_client("acme")
    >>> domains = query_service(client, "domains")
"""

__version__ = "0.1.2"
