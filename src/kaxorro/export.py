"""Configuration export and import with optional encryption.

This module provides functionality to export kaxorro configuration to
files and import it back, with optional password-based encryption for
protecting sensitive credentials.

Encryption uses the Fernet symmetric encryption scheme with PBKDF2
key derivation (480,000 iterations, SHA-256). The salt is stored with
the encrypted data, allowing decryption with just the password.

Features:
    - Export to YAML or JSON format
    - Optional AES encryption for credentials
    - Import with automatic format detection
    - Encrypted file detection

Example:
    >>> from kaxorro.export import export_config, import_config, is_encrypted
    >>> # Export with encryption
    >>> export_config(config_data, Path("backup.yaml"), password="secret")
    >>> # Check if encrypted
    >>> is_encrypted(Path("backup.yaml"))
    True
    >>> # Import with decryption
    >>> data = import_config(Path("backup.yaml"), password="secret")

Requirements:
    Encryption requires the `cryptography` package. Install with:
    ``pip install kaxorro[crypto]``

Security:
    - Uses PBKDF2 with 480,000 iterations for key derivation
    - Random 16-byte salt per encryption
    - Fernet (AES-128-CBC with HMAC) for encryption
    - Only credential values are encrypted, not structure
"""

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
"""Whether the cryptography package is available for encryption."""


def _derive_key(password: str, salt: bytes) -> bytes:
    """Derive encryption key from password using PBKDF2.

    Uses PBKDF2-HMAC-SHA256 with 480,000 iterations to derive a
    256-bit key suitable for Fernet encryption.

    Args:
        password: The user-provided password.
        salt: 16-byte random salt.

    Returns:
        URL-safe base64-encoded 32-byte key for Fernet.

    Raises:
        RuntimeError: If cryptography package is not installed.
    """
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
    """Encrypt a single string value using Fernet.

    Args:
        value: The plaintext string to encrypt.
        fernet: Initialized Fernet instance.

    Returns:
        Base64-encoded encrypted ciphertext.
    """
    return fernet.encrypt(value.encode()).decode()


def _decrypt_value(value: str, fernet: Any) -> str:
    """Decrypt a single Fernet-encrypted string.

    Args:
        value: Base64-encoded encrypted ciphertext.
        fernet: Initialized Fernet instance with correct key.

    Returns:
        Decrypted plaintext string.

    Raises:
        cryptography.fernet.InvalidToken: If decryption fails.
    """
    return fernet.decrypt(value.encode()).decode()


def encrypt_config(data: Dict[str, Any], password: str) -> Dict[str, Any]:
    """Encrypt credential values in configuration data.

    Encrypts all string values within provider credentials while
    preserving the configuration structure. Non-string values
    (e.g., booleans) are left unchanged.

    Args:
        data: Configuration dictionary with clients and providers.
        password: Password for key derivation.

    Returns:
        New dictionary with encrypted credentials and metadata:
        - ``_encrypted``: True (marker for encrypted files)
        - ``_salt``: Base64-encoded salt for key derivation
        - ``_version``: Encryption format version (currently 1)
        - ``clients``: Clients with encrypted credential values
        - ``aliases``: Unchanged aliases

    Raises:
        RuntimeError: If cryptography package is not installed.

    Example:
        >>> encrypted = encrypt_config(config_data, "mypassword")
        >>> encrypted["_encrypted"]
        True
    """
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
    """Decrypt credential values in encrypted configuration data.

    Reverses the encryption performed by encrypt_config(). Values
    that fail decryption (e.g., weren't encrypted) are kept as-is.

    Args:
        data: Encrypted configuration dictionary with ``_encrypted`` marker.
        password: Password used during encryption.

    Returns:
        Decrypted configuration dictionary without encryption metadata.
        Returns input unchanged if ``_encrypted`` is not True.

    Raises:
        RuntimeError: If cryptography package is not installed.

    Example:
        >>> decrypted = decrypt_config(encrypted_data, "mypassword")
        >>> "api_token" in decrypted["clients"]["acme"]["providers"]["cloudflare"]
        True
    """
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
    """Export configuration to a file.

    Writes the configuration to a YAML or JSON file, optionally
    encrypting credentials with a password.

    Args:
        config_data: Configuration dictionary to export.
        output_path: Destination file path.
        password: If provided, encrypt credentials with this password.
        format: Output format, either "yaml" (default) or "json".

    Example:
        >>> export_config(config._data, Path("backup.yaml"))
        >>> export_config(config._data, Path("secure.yaml"), password="secret")
        >>> export_config(config._data, Path("data.json"), format="json")
    """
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
    """Import configuration from a file.

    Reads configuration from a YAML or JSON file, automatically
    detecting the format. If the file is encrypted, decrypts it
    using the provided password.

    Args:
        input_path: Source file path.
        password: Password for decryption if file is encrypted.

    Returns:
        Decrypted configuration dictionary.

    Raises:
        ValueError: If file is encrypted but no password provided.
        FileNotFoundError: If input_path doesn't exist.

    Example:
        >>> data = import_config(Path("backup.yaml"))
        >>> data = import_config(Path("secure.yaml"), password="secret")
    """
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
    """Check if a configuration file is encrypted.

    Reads the file and checks for the ``_encrypted`` marker field.

    Args:
        path: Path to the configuration file.

    Returns:
        True if the file contains encrypted credentials, False otherwise.
        Returns False if the file cannot be read or parsed.

    Example:
        >>> is_encrypted(Path("backup.yaml"))
        False
        >>> is_encrypted(Path("secure.yaml"))
        True
    """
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
