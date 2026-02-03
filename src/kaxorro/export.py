"""Configuration export and import with optional encryption."""

import base64
import json
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

# Optional encryption support
try:
    from cryptography.fernet import Fernet
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

    HAS_CRYPTO = True
except ImportError:
    HAS_CRYPTO = False


def _derive_key(password: str, salt: bytes) -> bytes:
    """Derive encryption key from password using PBKDF2."""
    if not HAS_CRYPTO:
        raise RuntimeError("cryptography package not installed. Install with: pip install kaxorro[crypto]")

    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=480000,
    )
    return base64.urlsafe_b64encode(kdf.derive(password.encode()))


def _encrypt_value(value: str, fernet: Any) -> str:
    """Encrypt a single string value."""
    return fernet.encrypt(value.encode()).decode()


def _decrypt_value(value: str, fernet: Any) -> str:
    """Decrypt a single string value."""
    return fernet.decrypt(value.encode()).decode()


def encrypt_config(data: Dict[str, Any], password: str) -> Dict[str, Any]:
    """Encrypt credential values in config."""
    if not HAS_CRYPTO:
        raise RuntimeError("cryptography package not installed. Install with: pip install kaxorro[crypto]")

    import os

    salt = os.urandom(16)
    key = _derive_key(password, salt)
    fernet = Fernet(key)

    result: Dict[str, Any] = {
        "_encrypted": True,
        "_salt": base64.b64encode(salt).decode(),
        "_version": 1,
        "clients": {},
        "aliases": data.get("aliases", {}),
    }

    for client_name, client_data in data.get("clients", {}).items():
        result["clients"][client_name] = {
            "providers": {},
            "use": client_data.get("use", {}),
        }

        for provider, creds in client_data.get("providers", {}).items():
            encrypted_creds = {}
            for key_name, value in creds.items():
                if isinstance(value, str):
                    encrypted_creds[key_name] = _encrypt_value(value, fernet)
                else:
                    encrypted_creds[key_name] = value
            result["clients"][client_name]["providers"][provider] = encrypted_creds

    return result


def decrypt_config(data: Dict[str, Any], password: str) -> Dict[str, Any]:
    """Decrypt credential values in config."""
    if not data.get("_encrypted"):
        return data

    if not HAS_CRYPTO:
        raise RuntimeError("cryptography package not installed. Install with: pip install kaxorro[crypto]")

    salt = base64.b64decode(data["_salt"])
    key = _derive_key(password, salt)
    fernet = Fernet(key)

    result: Dict[str, Any] = {
        "clients": {},
        "aliases": data.get("aliases", {}),
    }

    for client_name, client_data in data.get("clients", {}).items():
        result["clients"][client_name] = {
            "providers": {},
            "use": client_data.get("use", {}),
        }

        for provider, creds in client_data.get("providers", {}).items():
            decrypted_creds = {}
            for key_name, value in creds.items():
                if isinstance(value, str):
                    try:
                        decrypted_creds[key_name] = _decrypt_value(value, fernet)
                    except Exception:
                        # If decryption fails, keep original (might not be encrypted)
                        decrypted_creds[key_name] = value
                else:
                    decrypted_creds[key_name] = value
            result["clients"][client_name]["providers"][provider] = decrypted_creds

    return result


def export_config(
    config_data: Dict[str, Any],
    output_path: Path,
    password: Optional[str] = None,
    format: str = "yaml",
) -> None:
    """Export configuration to file."""
    if password:
        data = encrypt_config(config_data, password)
    else:
        # Remove internal fields if present
        data = {k: v for k, v in config_data.items() if not k.startswith("_")}

    with open(output_path, "w") as f:
        if format == "json":
            json.dump(data, f, indent=2)
        else:
            yaml.dump(data, f, default_flow_style=False, sort_keys=False)


def import_config(
    input_path: Path,
    password: Optional[str] = None,
) -> Dict[str, Any]:
    """Import configuration from file."""
    with open(input_path) as f:
        content = f.read()

    # Detect format
    if input_path.suffix == ".json" or content.strip().startswith("{"):
        data = json.loads(content)
    else:
        data = yaml.safe_load(content)

    # Check if encrypted
    if data.get("_encrypted"):
        if not password:
            raise ValueError("Configuration is encrypted. Provide password with --password")
        data = decrypt_config(data, password)

    return data


def is_encrypted(path: Path) -> bool:
    """Check if a config file is encrypted."""
    try:
        with open(path) as f:
            content = f.read()

        if path.suffix == ".json" or content.strip().startswith("{"):
            data = json.loads(content)
        else:
            data = yaml.safe_load(content)

        return bool(data.get("_encrypted"))
    except Exception:
        return False
