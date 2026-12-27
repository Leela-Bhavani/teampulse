"""Symmetric encryption for secrets that must be stored server-side (GitHub PATs).

The key is derived from ``SECRET_KEY`` with HKDF-SHA256 and a context-specific salt, so the same
``SECRET_KEY`` rotates both JWTs and stored secrets, while the derived key is never equal to it.

Production note: for multi-tenant deployments where SECRET_KEY rotation must not orphan stored
tokens, supply ``SECRET_ENC_KEY`` (a stable key) - documented in docs/OPERATIONS.md.
"""
from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import settings
from app.core.exceptions import ValidationError


def _fernet() -> Fernet:
    material = (settings.SECRET_ENC_KEY or settings.SECRET_KEY).encode()
    derived = HKDF(
        algorithm=hashes.SHA256(), length=32, salt=b"teampulse.github.v1", info=b"github-token"
    ).derive(material)
    return Fernet(base64.urlsafe_b64encode(derived))


def encrypt_secret(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt_secret(ciphertext: str) -> str:
    try:
        return _fernet().decrypt(ciphertext.encode()).decode()
    except InvalidToken as exc:  # pragma: no cover - requires a rotated/invalid key
        raise ValidationError(
            "Stored credential could not be decrypted; reconnect the account"
        ) from exc


def fingerprint(secret: str) -> str:
    """Stable, non-reversible identifier used to detect duplicate/rotated tokens."""
    return hashlib.sha256(secret.encode()).hexdigest()


def hash_token(token: str) -> str:
    """SHA-256 of a refresh token - the plaintext is never persisted."""
    return hashlib.sha256(token.encode()).hexdigest()
