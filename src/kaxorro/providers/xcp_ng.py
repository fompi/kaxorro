"""XCP-ng / Xen provider implementation."""

import ssl
import xmlrpc.client
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from ..debug import debug_log
from ..exceptions import APIError, AuthenticationError
from .base import BaseProvider


class XCPngProvider(BaseProvider):
    """XCP-ng / Xen XAPI provider for physical servers with VMs."""

    PROVIDER_ID = "xcp-ng"
    PROVIDER_NAME = "XCP-ng"

    def __init__(self, credentials: Dict[str, str], test_mode: bool = False):
        super().__init__(credentials, test_mode)
        self._session: Optional[str] = None
        self._proxy: Optional[xmlrpc.client.ServerProxy] = None

        # Parse URL and normalize
        url = credentials.get("url", "")
        if not url:
            raise APIError("XCP-ng URL is required")

        # Ensure URL has scheme
        if not url.startswith("http://") and not url.startswith("https://"):
            url = f"https://{url}"

        # Parse and rebuild URL for XMLRPC endpoint
        parsed = urlparse(url)
        base_url = f"{parsed.scheme}://{parsed.netloc}"
        self._url = base_url
        self._xmlrpc_url = f"{base_url}/xmlrpc"

        self._user = credentials.get("user", "root")
        self._password = credentials.get("password", "")

        # SSL verification: disabled by default (XCP-ng typically uses self-signed certs)
        # Set verify_ssl=true in credentials to enable verification
        self._verify_ssl = credentials.get("verify_ssl", "").lower() in ("true", "1", "yes")

    def _connect(self) -> None:
        """Establish connection and authenticate."""
        if self._session:
            return

        debug_log(f"Connecting to XCP-ng at {self._url}")

        # Create SSL context
        context = ssl.create_default_context()
        if not self._verify_ssl:
            # Allow self-signed certs (common in XCP-ng installations)
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
            debug_log("SSL verification disabled (self-signed certs allowed)")

        try:
            self._proxy = xmlrpc.client.ServerProxy(
                self._xmlrpc_url,
                context=context,
                allow_none=True,
            )

            # Authenticate
            debug_log(f"Authenticating as {self._user}")
            result = self._proxy.session.login_with_password(
                self._user,
                self._password,
                "1.0",
                "kaxorro",
            )

            if result.get("Status") != "Success":
                error = result.get("ErrorDescription", ["Unknown error"])
                raise AuthenticationError(f"XCP-ng authentication failed: {error}")

            self._session = result.get("Value")
            debug_log(f"Authenticated, session: {self._session[:8]}...")

        except xmlrpc.client.Fault as e:
            raise APIError(f"XCP-ng XMLRPC error: {e.faultString}")
        except Exception as e:
            if "ssl" in str(e).lower() or "certificate" in str(e).lower():
                raise APIError(f"XCP-ng SSL error: {e}. Try http:// instead of https://")
            raise APIError(f"XCP-ng connection failed: {e}")

    def _call(self, method: str, *args) -> Any:
        """Make an XAPI call."""
        self._connect()

        debug_log(f"XAPI call: {method}")

        try:
            # Get the method from proxy
            parts = method.split(".")
            obj = self._proxy
            for part in parts:
                obj = getattr(obj, part)

            # Call with session as first argument
            result = obj(self._session, *args)

            if isinstance(result, dict):
                if result.get("Status") == "Success":
                    return result.get("Value")
                elif result.get("Status") == "Failure":
                    error = result.get("ErrorDescription", ["Unknown error"])
                    # Handle session expiry
                    if "SESSION_INVALID" in str(error):
                        self._session = None
                        self._connect()
                        return self._call(method, *args)
                    raise APIError(f"XCP-ng API error: {error}")

            return result

        except xmlrpc.client.Fault as e:
            raise APIError(f"XCP-ng XMLRPC error: {e.faultString}")

    def test_connection(self) -> bool:
        """Test if credentials are valid."""
        try:
            self._connect()
            # Try to get pool info as a simple test
            pools = self._call("pool.get_all")
            return pools is not None
        except (AuthenticationError, APIError):
            return False

    def get_vms(self) -> List[Dict[str, Any]]:
        """Get list of VMs running on this XCP-ng host."""
        vm_refs = self._call("VM.get_all")
        vms = []

        for vm_ref in vm_refs:
            try:
                record = self._call("VM.get_record", vm_ref)

                # Skip templates and control domains
                if record.get("is_a_template", False):
                    continue
                if record.get("is_control_domain", False):
                    continue

                # Get primary IP and agent info from guest metrics if available
                ip = ""
                ipv6 = ""
                os_version = ""
                agent_version = ""
                guest_metrics_ref = record.get("guest_metrics", "OpaqueRef:NULL")
                if guest_metrics_ref and guest_metrics_ref != "OpaqueRef:NULL":
                    try:
                        metrics = self._call("VM_guest_metrics.get_record", guest_metrics_ref)
                        networks = metrics.get("networks", {})
                        # Get first IPv4 and IPv6
                        for key, value in networks.items():
                            if not ip and "." in value:
                                ip = value
                            elif not ipv6 and ":" in value:
                                ipv6 = value
                        # Get OS and agent version
                        os_info = metrics.get("os_version", {})
                        os_version = os_info.get("name", "") or os_info.get("distro", "")
                        other = metrics.get("other", {})
                        agent_version = other.get("feature-xs-tools", "") or other.get("feature-xe-tools", "")
                    except Exception:
                        pass

                # Get host location
                resident_on = record.get("resident_on", "")
                host_name = ""
                if resident_on and resident_on != "OpaqueRef:NULL":
                    try:
                        host_record = self._call("host.get_record", resident_on)
                        host_name = host_record.get("name_label", "")
                    except Exception:
                        pass

                # Map power state
                power_state = record.get("power_state", "unknown").lower()
                status_map = {
                    "running": "running",
                    "halted": "stopped",
                    "paused": "paused",
                    "suspended": "suspended",
                }
                status = status_map.get(power_state, power_state)

                # Get memory and CPU
                memory_bytes = int(record.get("memory_static_max", 0))
                memory_mb = memory_bytes // (1024 * 1024)
                memory_gb = memory_bytes // (1024 * 1024 * 1024)
                vcpus = int(record.get("VCPUs_max", 0))

                # Get disk size from VBDs
                disk_gb = 0
                vbd_refs = record.get("VBDs", [])
                for vbd_ref in vbd_refs:
                    try:
                        vbd = self._call("VBD.get_record", vbd_ref)
                        if vbd.get("type") == "Disk":
                            vdi_ref = vbd.get("VDI")
                            if vdi_ref and vdi_ref != "OpaqueRef:NULL":
                                vdi = self._call("VDI.get_record", vdi_ref)
                                disk_gb += int(vdi.get("virtual_size", 0)) // (1024 * 1024 * 1024)
                    except Exception:
                        pass

                vms.append({
                    "id": record.get("uuid", ""),
                    "name": record.get("name_label", ""),
                    "status": status,
                    "type": f"{vcpus}vCPU/{memory_mb}MB",
                    "cpus": vcpus,
                    "memory": memory_gb if memory_gb > 0 else memory_mb / 1024,
                    "disk": disk_gb,
                    "datacenter": host_name,
                    "location": "",
                    "ip": ip,
                    "ipv6": ipv6,
                    "image": record.get("name_description", ""),
                    "os": os_version,
                    "agent": agent_version,
                    "labels": {},
                    "created": "",
                    "rescue": False,
                    "locked": False,
                    "protected": False,
                    "backup_window": "",
                    "volumes": 0,
                    "load_balancers": 0,
                    "traffic_out": "",
                    "traffic_in": "",
                    "provider": self._get_provider_id(),
                })

            except Exception as e:
                debug_log(f"Error getting VM {vm_ref}: {e}")
                continue

        return vms

    def get_pcs(self) -> List[Dict[str, Any]]:
        """Get list of physical hosts in this XCP-ng pool."""
        host_refs = self._call("host.get_all")
        hosts = []

        for host_ref in host_refs:
            try:
                record = self._call("host.get_record", host_ref)

                # Get primary IP
                address = record.get("address", "")

                # Get hardware info from software_version
                sw_version = record.get("software_version", {})
                product = sw_version.get("product_brand", "XCP-ng")
                product_version = sw_version.get("product_version", "")
                if product_version:
                    product = f"{product} {product_version}"

                # Get CPU info
                cpu_info = record.get("cpu_info", {})
                cpu_count = cpu_info.get("cpu_count", "?")
                cpu_model = cpu_info.get("modelname", "")
                if cpu_model:
                    # Shorten model name
                    cpu_model = cpu_model.split("@")[0].strip()

                # Get memory
                metrics_ref = record.get("metrics", "")
                memory_gb = 0
                if metrics_ref and metrics_ref != "OpaqueRef:NULL":
                    try:
                        metrics = self._call("host_metrics.get_record", metrics_ref)
                        memory_total = int(metrics.get("memory_total", 0))
                        memory_gb = memory_total // (1024 * 1024 * 1024)
                    except Exception:
                        pass

                # Determine status
                enabled = record.get("enabled", False)
                status = "ready" if enabled else "disabled"

                hosts.append({
                    "id": record.get("uuid", ""),
                    "name": record.get("name_label", ""),
                    "ip": address,
                    "product": product,
                    "datacenter": f"{cpu_count} CPU / {memory_gb}GB",
                    "status": status,
                    "cpu_info": cpu_model,
                    "paid_until": "",  # Not applicable for XCP-ng hosts
                    "provider": self._get_provider_id(),
                })

            except Exception as e:
                debug_log(f"Error getting host {host_ref}: {e}")
                continue

        return hosts

    def _get_provider_id(self) -> str:
        """Get provider ID (may include instance name)."""
        instance_name = self.credentials.get("_instance_name")
        if instance_name:
            return f"xcp-ng:{instance_name}"
        return self.PROVIDER_ID

    def close(self) -> None:
        """Logout and cleanup."""
        if self._session and self._proxy:
            try:
                self._proxy.session.logout(self._session)
                debug_log("Logged out from XCP-ng")
            except Exception:
                pass
        self._session = None
        self._proxy = None
