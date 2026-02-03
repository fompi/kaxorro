"""Tests for XCP-ng provider."""

import pytest
from unittest.mock import MagicMock, patch

from kaxorro.providers.xcp_ng import XCPngProvider
from kaxorro.exceptions import APIError, AuthenticationError


class TestXCPngProviderInit:
    """Tests for XCPngProvider initialization."""

    def test_url_required(self):
        with pytest.raises(APIError, match="URL is required"):
            XCPngProvider({})

    def test_url_https_default(self):
        provider = XCPngProvider({"url": "192.168.1.100", "password": "test"})
        assert provider._url == "https://192.168.1.100"

    def test_url_preserves_scheme(self):
        provider = XCPngProvider({"url": "http://192.168.1.100", "password": "test"})
        assert provider._url == "http://192.168.1.100"

    def test_default_user(self):
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        assert provider._user == "root"

    def test_custom_user(self):
        provider = XCPngProvider({"url": "test.local", "user": "admin", "password": "test"})
        assert provider._user == "admin"

    def test_verify_ssl_default(self):
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        assert provider._verify_ssl is False

    def test_verify_ssl_enabled(self):
        provider = XCPngProvider({"url": "test.local", "password": "test", "verify_ssl": "true"})
        assert provider._verify_ssl is True

    def test_verify_ssl_yes(self):
        provider = XCPngProvider({"url": "test.local", "password": "test", "verify_ssl": "yes"})
        assert provider._verify_ssl is True


class TestXCPngProviderGetProviderId:
    """Tests for provider ID generation."""

    def test_base_provider_id(self):
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        assert provider._get_provider_id() == "xcp-ng"

    def test_instance_provider_id(self):
        provider = XCPngProvider({
            "url": "test.local",
            "password": "test",
            "_instance_name": "myserver",
        })
        assert provider._get_provider_id() == "xcp-ng:myserver"


class TestXCPngProviderConnection:
    """Tests for connection handling."""

    def test_connect_creates_proxy(self):
        provider = XCPngProvider({"url": "test.local", "password": "test"})

        mock_proxy = MagicMock()
        mock_proxy.session.login_with_password.return_value = {
            "Status": "Success",
            "Value": "session_123",
        }

        with patch("xmlrpc.client.ServerProxy", return_value=mock_proxy):
            provider._connect()

        assert provider._session == "session_123"

    def test_connect_auth_failure(self):
        """Test that authentication failure raises APIError.

        Note: AuthenticationError is raised internally but caught and wrapped
        in APIError by the exception handler.
        """
        provider = XCPngProvider({"url": "test.local", "password": "wrong"})

        mock_proxy = MagicMock()
        mock_proxy.session.login_with_password.return_value = {
            "Status": "Failure",
            "ErrorDescription": ["AUTH_FAILED"],
        }

        with patch("xmlrpc.client.ServerProxy", return_value=mock_proxy):
            # AuthenticationError is caught and wrapped in APIError
            with pytest.raises(APIError) as exc_info:
                provider._connect()
            assert "AUTH_FAILED" in str(exc_info.value)

    def test_close_logs_out(self):
        """Test that close() logs out from the session."""
        provider = XCPngProvider({"url": "test.local", "password": "test"})

        # Set up mock proxy before setting session
        mock_proxy = MagicMock()
        provider._proxy = mock_proxy
        provider._session = "session_123"

        provider.close()

        # After close(), _proxy is set to None, so check the mock directly
        mock_proxy.session.logout.assert_called_once_with("session_123")
        assert provider._session is None
        assert provider._proxy is None


class TestXCPngProviderVMs:
    """Tests for VM operations."""

    def test_get_vms_filters_templates(self):
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        provider._session = "session"
        provider._proxy = MagicMock()

        # Mock _call to return test data
        def mock_call(method, *args):
            if method == "VM.get_all":
                return ["vm1", "vm2", "vm3"]
            if method == "VM.get_record":
                vm_ref = args[0]
                if vm_ref == "vm1":
                    return {"uuid": "1", "name_label": "real-vm", "is_a_template": False, "is_control_domain": False, "power_state": "Running", "VCPUs_max": 2, "memory_static_max": 4294967296}
                elif vm_ref == "vm2":
                    return {"uuid": "2", "name_label": "template", "is_a_template": True, "is_control_domain": False}
                elif vm_ref == "vm3":
                    return {"uuid": "3", "name_label": "dom0", "is_a_template": False, "is_control_domain": True}
            return None

        with patch.object(provider, "_call", side_effect=mock_call):
            vms = provider.get_vms()

        # Should only return the real VM, not templates or control domains
        assert len(vms) == 1
        assert vms[0]["name"] == "real-vm"

    def test_get_vms_maps_power_state(self):
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        provider._session = "session"

        def mock_call(method, *args):
            if method == "VM.get_all":
                return ["vm1"]
            if method == "VM.get_record":
                return {
                    "uuid": "1",
                    "name_label": "test-vm",
                    "is_a_template": False,
                    "is_control_domain": False,
                    "power_state": "Halted",
                    "VCPUs_max": 1,
                    "memory_static_max": 1073741824,
                }
            return None

        with patch.object(provider, "_call", side_effect=mock_call):
            vms = provider.get_vms()

        assert vms[0]["status"] == "stopped"


class TestXCPngProviderHosts:
    """Tests for physical host operations."""

    def test_get_pcs_includes_cpu_info(self):
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        provider._session = "session"

        def mock_call(method, *args):
            if method == "host.get_all":
                return ["host1"]
            if method == "host.get_record":
                return {
                    "uuid": "1",
                    "name_label": "xen-host-1",
                    "address": "192.168.1.100",
                    "enabled": True,
                    "software_version": {"product_brand": "XCP-ng", "product_version": "8.2"},
                    "cpu_info": {"cpu_count": "8", "modelname": "Intel Xeon @ 3.0GHz"},
                    "metrics": "metrics_ref",
                }
            if method == "host_metrics.get_record":
                return {"memory_total": 68719476736}  # 64GB
            return None

        with patch.object(provider, "_call", side_effect=mock_call):
            hosts = provider.get_pcs()

        assert len(hosts) == 1
        assert hosts[0]["name"] == "xen-host-1"
        assert hosts[0]["cpu_info"] == "Intel Xeon"
        assert hosts[0]["product"] == "XCP-ng 8.2"
        assert "64" in hosts[0]["datacenter"]  # Memory in datacenter field

    def test_get_pcs_disabled_host(self):
        """Test that disabled hosts show correct status."""
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        provider._session = "session"

        def mock_call(method, *args):
            if method == "host.get_all":
                return ["host1"]
            if method == "host.get_record":
                return {
                    "uuid": "1",
                    "name_label": "disabled-host",
                    "address": "192.168.1.100",
                    "enabled": False,
                    "software_version": {},
                    "cpu_info": {},
                    "metrics": "OpaqueRef:NULL",
                }
            return None

        with patch.object(provider, "_call", side_effect=mock_call):
            hosts = provider.get_pcs()

        assert hosts[0]["status"] == "disabled"
        assert hosts[0]["product"] == "XCP-ng"

    def test_get_pcs_metrics_failure(self):
        """Test that host is still returned if metrics fetch fails."""
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        provider._session = "session"

        def mock_call(method, *args):
            if method == "host.get_all":
                return ["host1"]
            if method == "host.get_record":
                return {
                    "uuid": "1",
                    "name_label": "host-1",
                    "address": "192.168.1.100",
                    "enabled": True,
                    "software_version": {},
                    "cpu_info": {"cpu_count": "4"},
                    "metrics": "metrics_ref",
                }
            if method == "host_metrics.get_record":
                raise Exception("Metrics not available")
            return None

        with patch.object(provider, "_call", side_effect=mock_call):
            hosts = provider.get_pcs()

        assert len(hosts) == 1
        assert hosts[0]["name"] == "host-1"

    def test_get_pcs_error_continues(self):
        """Test that error on one host doesn't break the whole operation."""
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        provider._session = "session"

        def mock_call(method, *args):
            if method == "host.get_all":
                return ["host1", "host2"]
            if method == "host.get_record":
                host_ref = args[0]
                if host_ref == "host1":
                    raise Exception("Host not accessible")
                return {
                    "uuid": "2",
                    "name_label": "host-2",
                    "address": "192.168.1.101",
                    "enabled": True,
                    "software_version": {},
                    "cpu_info": {},
                    "metrics": "OpaqueRef:NULL",
                }
            return None

        with patch.object(provider, "_call", side_effect=mock_call):
            hosts = provider.get_pcs()

        # Should still return host2 despite error on host1
        assert len(hosts) == 1
        assert hosts[0]["name"] == "host-2"


class TestXCPngProviderVMsAdvanced:
    """Advanced tests for VM operations."""

    def test_get_vms_with_guest_metrics(self):
        """Test that guest metrics are fetched for IP addresses."""
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        provider._session = "session"

        def mock_call(method, *args):
            if method == "VM.get_all":
                return ["vm1"]
            if method == "VM.get_record":
                return {
                    "uuid": "1",
                    "name_label": "web-server",
                    "is_a_template": False,
                    "is_control_domain": False,
                    "power_state": "Running",
                    "VCPUs_max": 4,
                    "memory_static_max": 8589934592,  # 8GB
                    "guest_metrics": "gm_ref",
                    "resident_on": "host_ref",
                    "name_description": "Ubuntu 22.04",
                }
            if method == "VM_guest_metrics.get_record":
                return {
                    "networks": {
                        "0/ip": "192.168.1.50",
                        "0/ipv6": "2001:db8::1",
                    }
                }
            if method == "host.get_record":
                return {"name_label": "xen-host-1"}
            return None

        with patch.object(provider, "_call", side_effect=mock_call):
            vms = provider.get_vms()

        assert len(vms) == 1
        assert vms[0]["ip"] == "192.168.1.50"
        assert vms[0]["ipv6"] == "2001:db8::1"
        assert vms[0]["datacenter"] == "xen-host-1"
        assert vms[0]["image"] == "Ubuntu 22.04"

    def test_get_vms_null_guest_metrics(self):
        """Test VMs with OpaqueRef:NULL guest metrics."""
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        provider._session = "session"

        def mock_call(method, *args):
            if method == "VM.get_all":
                return ["vm1"]
            if method == "VM.get_record":
                return {
                    "uuid": "1",
                    "name_label": "offline-vm",
                    "is_a_template": False,
                    "is_control_domain": False,
                    "power_state": "Halted",
                    "VCPUs_max": 2,
                    "memory_static_max": 2147483648,
                    "guest_metrics": "OpaqueRef:NULL",
                    "resident_on": "OpaqueRef:NULL",
                }
            return None

        with patch.object(provider, "_call", side_effect=mock_call):
            vms = provider.get_vms()

        assert len(vms) == 1
        assert vms[0]["ip"] == ""
        assert vms[0]["datacenter"] == ""

    def test_get_vms_guest_metrics_error(self):
        """Test that guest metrics error doesn't break VM listing."""
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        provider._session = "session"

        def mock_call(method, *args):
            if method == "VM.get_all":
                return ["vm1"]
            if method == "VM.get_record":
                return {
                    "uuid": "1",
                    "name_label": "test-vm",
                    "is_a_template": False,
                    "is_control_domain": False,
                    "power_state": "Running",
                    "VCPUs_max": 1,
                    "memory_static_max": 1073741824,
                    "guest_metrics": "gm_ref",
                    "resident_on": "host_ref",
                }
            if method == "VM_guest_metrics.get_record":
                raise Exception("Guest agent not installed")
            if method == "host.get_record":
                raise Exception("Host not accessible")
            return None

        with patch.object(provider, "_call", side_effect=mock_call):
            vms = provider.get_vms()

        assert len(vms) == 1
        assert vms[0]["ip"] == ""
        assert vms[0]["datacenter"] == ""

    def test_get_vms_paused_and_suspended(self):
        """Test power state mapping for paused and suspended VMs."""
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        provider._session = "session"

        def mock_call(method, *args):
            if method == "VM.get_all":
                return ["vm1", "vm2"]
            if method == "VM.get_record":
                vm_ref = args[0]
                base = {
                    "is_a_template": False,
                    "is_control_domain": False,
                    "VCPUs_max": 1,
                    "memory_static_max": 1073741824,
                }
                if vm_ref == "vm1":
                    return {**base, "uuid": "1", "name_label": "paused-vm", "power_state": "Paused"}
                elif vm_ref == "vm2":
                    return {**base, "uuid": "2", "name_label": "suspended-vm", "power_state": "Suspended"}
            return None

        with patch.object(provider, "_call", side_effect=mock_call):
            vms = provider.get_vms()

        assert len(vms) == 2
        statuses = {vm["name"]: vm["status"] for vm in vms}
        assert statuses["paused-vm"] == "paused"
        assert statuses["suspended-vm"] == "suspended"

    def test_get_vms_error_continues(self):
        """Test that error on one VM doesn't break the whole operation."""
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        provider._session = "session"

        def mock_call(method, *args):
            if method == "VM.get_all":
                return ["vm1", "vm2"]
            if method == "VM.get_record":
                vm_ref = args[0]
                if vm_ref == "vm1":
                    raise Exception("VM not accessible")
                return {
                    "uuid": "2",
                    "name_label": "working-vm",
                    "is_a_template": False,
                    "is_control_domain": False,
                    "power_state": "Running",
                    "VCPUs_max": 1,
                    "memory_static_max": 1073741824,
                }
            return None

        with patch.object(provider, "_call", side_effect=mock_call):
            vms = provider.get_vms()

        # Should still return vm2 despite error on vm1
        assert len(vms) == 1
        assert vms[0]["name"] == "working-vm"


class TestXCPngProviderAPICall:
    """Tests for the _call method."""

    def test_call_success(self):
        """Test successful API call."""
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        provider._session = "session"

        mock_proxy = MagicMock()
        mock_proxy.pool.get_all.return_value = {"Status": "Success", "Value": ["pool1"]}
        provider._proxy = mock_proxy

        result = provider._call("pool.get_all")
        assert result == ["pool1"]

    def test_call_failure(self):
        """Test API call failure."""
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        provider._session = "session"

        mock_proxy = MagicMock()
        mock_proxy.pool.get_all.return_value = {
            "Status": "Failure",
            "ErrorDescription": ["SOME_ERROR", "details"],
        }
        provider._proxy = mock_proxy

        with pytest.raises(APIError) as exc_info:
            provider._call("pool.get_all")
        assert "SOME_ERROR" in str(exc_info.value)

    def test_call_session_invalid_retry(self):
        """Test that SESSION_INVALID triggers reconnection."""
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        provider._session = "old_session"

        call_count = [0]

        mock_proxy = MagicMock()

        def mock_get_all(session, *args):
            call_count[0] += 1
            if call_count[0] == 1:
                return {
                    "Status": "Failure",
                    "ErrorDescription": ["SESSION_INVALID"],
                }
            return {"Status": "Success", "Value": ["pool1"]}

        mock_proxy.pool.get_all.side_effect = mock_get_all
        mock_proxy.session.login_with_password.return_value = {
            "Status": "Success",
            "Value": "new_session",
        }
        provider._proxy = mock_proxy

        with patch("xmlrpc.client.ServerProxy", return_value=mock_proxy):
            result = provider._call("pool.get_all")

        assert result == ["pool1"]
        assert call_count[0] == 2  # Called twice (first failed, second succeeded)

    def test_call_xmlrpc_fault(self):
        """Test handling of XMLRPC Fault."""
        import xmlrpc.client
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        provider._session = "session"

        mock_proxy = MagicMock()
        mock_proxy.pool.get_all.side_effect = xmlrpc.client.Fault(1, "XMLRPC error")
        provider._proxy = mock_proxy

        with pytest.raises(APIError) as exc_info:
            provider._call("pool.get_all")
        assert "XMLRPC error" in str(exc_info.value)


class TestXCPngProviderTestConnection:
    """Tests for test_connection method."""

    def test_test_connection_success(self):
        """Test successful connection test."""
        provider = XCPngProvider({"url": "test.local", "password": "test"})

        mock_proxy = MagicMock()
        mock_proxy.session.login_with_password.return_value = {
            "Status": "Success",
            "Value": "session_123",
        }
        mock_proxy.pool.get_all.return_value = {
            "Status": "Success",
            "Value": ["pool1"],
        }

        with patch("xmlrpc.client.ServerProxy", return_value=mock_proxy):
            result = provider.test_connection()

        assert result is True

    def test_test_connection_failure(self):
        """Test failed connection test."""
        provider = XCPngProvider({"url": "test.local", "password": "wrong"})

        mock_proxy = MagicMock()
        mock_proxy.session.login_with_password.return_value = {
            "Status": "Failure",
            "ErrorDescription": ["AUTH_FAILED"],
        }

        with patch("xmlrpc.client.ServerProxy", return_value=mock_proxy):
            result = provider.test_connection()

        assert result is False


class TestXCPngProviderSSLErrors:
    """Tests for SSL error handling."""

    def test_connect_ssl_error(self):
        """Test SSL error handling."""
        provider = XCPngProvider({"url": "https://test.local", "password": "test"})

        with patch("xmlrpc.client.ServerProxy") as mock_class:
            mock_class.side_effect = Exception("ssl certificate verify failed")

            with pytest.raises(APIError) as exc_info:
                provider._connect()

            assert "SSL" in str(exc_info.value)
            assert "http://" in str(exc_info.value)  # Should suggest HTTP

    def test_connect_certificate_error(self):
        """Test certificate error handling."""
        provider = XCPngProvider({"url": "https://test.local", "password": "test"})

        with patch("xmlrpc.client.ServerProxy") as mock_class:
            mock_class.side_effect = Exception("certificate has expired")

            with pytest.raises(APIError) as exc_info:
                provider._connect()

            assert "SSL" in str(exc_info.value)

    def test_connect_xmlrpc_fault(self):
        """Test XMLRPC Fault during connection."""
        import xmlrpc.client
        provider = XCPngProvider({"url": "test.local", "password": "test"})

        with patch("xmlrpc.client.ServerProxy") as mock_class:
            mock_proxy = MagicMock()
            mock_proxy.session.login_with_password.side_effect = xmlrpc.client.Fault(
                1, "Connection refused"
            )
            mock_class.return_value = mock_proxy

            with pytest.raises(APIError) as exc_info:
                provider._connect()

            assert "XMLRPC error" in str(exc_info.value)

    def test_connect_generic_error(self):
        """Test generic error during connection."""
        provider = XCPngProvider({"url": "test.local", "password": "test"})

        with patch("xmlrpc.client.ServerProxy") as mock_class:
            mock_class.side_effect = Exception("Network unreachable")

            with pytest.raises(APIError) as exc_info:
                provider._connect()

            assert "connection failed" in str(exc_info.value).lower()


class TestXCPngProviderClose:
    """Tests for close method."""

    def test_close_with_no_session(self):
        """Test close when no session exists."""
        provider = XCPngProvider({"url": "test.local", "password": "test"})
        # Should not raise
        provider.close()

    def test_close_logout_error_ignored(self):
        """Test that logout errors are ignored during close."""
        provider = XCPngProvider({"url": "test.local", "password": "test"})

        mock_proxy = MagicMock()
        mock_proxy.session.logout.side_effect = Exception("Logout failed")
        provider._proxy = mock_proxy
        provider._session = "session_123"

        # Should not raise
        provider.close()
        assert provider._session is None
        assert provider._proxy is None
