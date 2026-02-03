"""Tests for configuration export/import with encryption."""

import json
import pytest
from pathlib import Path

import yaml

from kaxorro.export import (
    decrypt_config,
    encrypt_config,
    export_config,
    import_config,
    is_encrypted,
    HAS_CRYPTO,
)


# Skip all encryption tests if cryptography is not installed
pytestmark = pytest.mark.skipif(not HAS_CRYPTO, reason="cryptography not installed")


@pytest.fixture
def sample_config():
    """Sample configuration data."""
    return {
        "clients": {
            "test-client": {
                "providers": {
                    "cloudflare": {"api_token": "secret_token_123"},
                    "hetzner-cloud": {"token": "hcloud_456"},
                },
                "use": {"domains": ["cloudflare"]},
            }
        },
        "aliases": {"tc": "test-client"},
    }


class TestEncryptDecrypt:
    """Tests for encryption and decryption."""

    def test_encrypt_decrypt_roundtrip(self, sample_config):
        password = "test_password_123"
        encrypted = encrypt_config(sample_config, password)

        assert encrypted.get("_encrypted") is True
        assert "_salt" in encrypted
        assert encrypted["clients"]["test-client"]["providers"]["cloudflare"]["api_token"] != "secret_token_123"

        decrypted = decrypt_config(encrypted, password)
        assert decrypted["clients"]["test-client"]["providers"]["cloudflare"]["api_token"] == "secret_token_123"

    def test_decrypt_wrong_password(self, sample_config):
        """Test decryption with wrong password returns garbled/unchanged data.

        Note: The implementation catches decryption errors per-value and keeps
        the original encrypted value if decryption fails. This is intentional
        to handle mixed encrypted/unencrypted values gracefully.
        """
        password = "correct_password"
        wrong_password = "wrong_password"

        encrypted = encrypt_config(sample_config, password)
        encrypted_token = encrypted["clients"]["test-client"]["providers"]["cloudflare"]["api_token"]

        # Decryption with wrong password won't raise - it keeps encrypted values
        result = decrypt_config(encrypted, wrong_password)

        # The token should still be the encrypted value (unchanged)
        result_token = result["clients"]["test-client"]["providers"]["cloudflare"]["api_token"]
        assert result_token == encrypted_token
        # And definitely NOT the original secret
        assert result_token != "secret_token_123"

    def test_decrypt_unencrypted(self, sample_config):
        # Should return data unchanged if not encrypted
        result = decrypt_config(sample_config, "any_password")
        assert result == sample_config

    def test_preserves_aliases(self, sample_config):
        password = "test_password"
        encrypted = encrypt_config(sample_config, password)

        # Aliases should not be encrypted
        assert encrypted["aliases"] == {"tc": "test-client"}

    def test_preserves_use_bindings(self, sample_config):
        password = "test_password"
        encrypted = encrypt_config(sample_config, password)
        decrypted = decrypt_config(encrypted, password)

        assert decrypted["clients"]["test-client"]["use"] == {"domains": ["cloudflare"]}


class TestExportImport:
    """Tests for file export and import."""

    def test_export_yaml_unencrypted(self, sample_config, tmp_path):
        output_file = tmp_path / "config.yaml"
        export_config(sample_config, output_file, format="yaml")

        with open(output_file) as f:
            loaded = yaml.safe_load(f)

        assert loaded["clients"]["test-client"]["providers"]["cloudflare"]["api_token"] == "secret_token_123"

    def test_export_json_unencrypted(self, sample_config, tmp_path):
        output_file = tmp_path / "config.json"
        export_config(sample_config, output_file, format="json")

        with open(output_file) as f:
            loaded = json.load(f)

        assert loaded["clients"]["test-client"]["providers"]["cloudflare"]["api_token"] == "secret_token_123"

    def test_export_yaml_encrypted(self, sample_config, tmp_path):
        output_file = tmp_path / "config.yaml"
        password = "export_password"
        export_config(sample_config, output_file, password=password, format="yaml")

        with open(output_file) as f:
            loaded = yaml.safe_load(f)

        assert loaded.get("_encrypted") is True
        assert loaded["clients"]["test-client"]["providers"]["cloudflare"]["api_token"] != "secret_token_123"

    def test_import_yaml(self, sample_config, tmp_path):
        output_file = tmp_path / "config.yaml"
        export_config(sample_config, output_file, format="yaml")

        imported = import_config(output_file)
        assert imported["clients"]["test-client"]["providers"]["cloudflare"]["api_token"] == "secret_token_123"

    def test_import_json(self, sample_config, tmp_path):
        output_file = tmp_path / "config.json"
        export_config(sample_config, output_file, format="json")

        imported = import_config(output_file)
        assert imported["clients"]["test-client"]["providers"]["cloudflare"]["api_token"] == "secret_token_123"

    def test_import_encrypted_with_password(self, sample_config, tmp_path):
        output_file = tmp_path / "config.yaml"
        password = "import_password"
        export_config(sample_config, output_file, password=password)

        imported = import_config(output_file, password=password)
        assert imported["clients"]["test-client"]["providers"]["cloudflare"]["api_token"] == "secret_token_123"

    def test_import_encrypted_without_password(self, sample_config, tmp_path):
        output_file = tmp_path / "config.yaml"
        export_config(sample_config, output_file, password="secret")

        with pytest.raises(ValueError, match="encrypted"):
            import_config(output_file)


class TestIsEncrypted:
    """Tests for encryption detection."""

    def test_is_encrypted_true(self, sample_config, tmp_path):
        output_file = tmp_path / "config.yaml"
        export_config(sample_config, output_file, password="test")

        assert is_encrypted(output_file) is True

    def test_is_encrypted_false(self, sample_config, tmp_path):
        output_file = tmp_path / "config.yaml"
        export_config(sample_config, output_file)

        assert is_encrypted(output_file) is False

    def test_is_encrypted_invalid_file(self, tmp_path):
        invalid_file = tmp_path / "invalid.yaml"
        invalid_file.write_text("not: valid: yaml: {{{{")

        assert is_encrypted(invalid_file) is False

    def test_is_encrypted_missing_file(self, tmp_path):
        missing_file = tmp_path / "missing.yaml"
        assert is_encrypted(missing_file) is False


class TestExportImportEdgeCases:
    """Additional edge case tests for export/import."""

    def test_export_json_encrypted(self, sample_config, tmp_path):
        """Test exporting to JSON with encryption."""
        output_file = tmp_path / "config.json"
        password = "json_password"
        export_config(sample_config, output_file, password=password, format="json")

        with open(output_file) as f:
            loaded = json.load(f)

        assert loaded.get("_encrypted") is True
        # Now import it back
        imported = import_config(output_file, password=password)
        assert imported["clients"]["test-client"]["providers"]["cloudflare"]["api_token"] == "secret_token_123"

    def test_import_detects_format_by_extension(self, sample_config, tmp_path):
        """Test that import detects format by file extension."""
        # Test JSON
        json_file = tmp_path / "config.json"
        export_config(sample_config, json_file, format="json")
        imported = import_config(json_file)
        assert "test-client" in imported["clients"]

        # Test YAML with .yml extension
        yml_file = tmp_path / "config.yml"
        export_config(sample_config, yml_file, format="yaml")
        imported = import_config(yml_file)
        assert "test-client" in imported["clients"]

    def test_encrypt_empty_config(self, tmp_path):
        """Test encrypting empty configuration."""
        empty_config = {"clients": {}, "aliases": {}}
        password = "test"
        encrypted = encrypt_config(empty_config, password)

        assert encrypted.get("_encrypted") is True
        decrypted = decrypt_config(encrypted, password)
        assert decrypted == empty_config

    def test_encrypt_nested_credentials(self, tmp_path):
        """Test encrypting deeply nested credential values."""
        config = {
            "clients": {
                "client1": {
                    "providers": {
                        "provider1": {
                            "api_token": "secret1",
                            "nested": {
                                "key": "should_stay_unencrypted"
                            }
                        }
                    }
                }
            },
            "aliases": {}
        }
        password = "test"
        encrypted = encrypt_config(config, password)
        # api_token should be encrypted
        assert encrypted["clients"]["client1"]["providers"]["provider1"]["api_token"] != "secret1"
        decrypted = decrypt_config(encrypted, password)
        assert decrypted["clients"]["client1"]["providers"]["provider1"]["api_token"] == "secret1"
