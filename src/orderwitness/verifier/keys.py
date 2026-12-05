"""The verifier's private signing key. Only the verifier may import this module."""

from __future__ import annotations

import os
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

PRIVATE_KEY_FILE = "verifier.key"
PUBLIC_KEY_FILE = "verifier.pub"


def generate_key(key_dir: Path) -> Path:
    """Create a key pair in ``key_dir`` (mode 0700) and return the public key's path.

    The private key is written with mode 0600 and is never overwritten: a
    replaced key would orphan every verdict it signed.
    """
    private_path = key_dir / PRIVATE_KEY_FILE
    if private_path.exists():
        raise FileExistsError(f"a verifier key already exists at {private_path}")
    key_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    key_dir.chmod(0o700)
    private_key = Ed25519PrivateKey.generate()
    private_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    descriptor = os.open(private_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(private_pem)
    public_path = key_dir / PUBLIC_KEY_FILE
    public_path.write_bytes(
        private_key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )
    return public_path


def load_private_key(key_dir: Path) -> Ed25519PrivateKey:
    """Load the private key, refusing one that other users could read."""
    private_path = key_dir / PRIVATE_KEY_FILE
    if private_path.stat().st_mode & 0o077:
        raise PermissionError(f"{private_path} must not be readable by group or others")
    key = serialization.load_pem_private_key(private_path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("the verifier key is not an Ed25519 private key")
    return key
