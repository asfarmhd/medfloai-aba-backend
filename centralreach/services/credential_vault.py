"""
Fernet-encrypted credential storage.

Per-clinic CentralReach passwords are encrypted with a single symmetric key
(`settings.CR_ENCRYPTION_KEY`) before they hit the database. Rotating the key
is a Phase-2 concern (re-encrypt all rows under a new key); Phase 1 keeps one
key.

Generate a key with:
    python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
"""
from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


class CredentialVaultError(Exception):
    """Raised when encryption/decryption fails."""


def _fernet() -> Fernet:
    key = (settings.CR_ENCRYPTION_KEY or '').encode() if settings.CR_ENCRYPTION_KEY else None
    if not key:
        raise CredentialVaultError(
            "CR_ENCRYPTION_KEY is not set. Generate one with "
            "'python -c \"from cryptography.fernet import Fernet; "
            "print(Fernet.generate_key().decode())\"' and put it in .env."
        )
    try:
        return Fernet(key)
    except (ValueError, TypeError) as exc:
        raise CredentialVaultError(f"CR_ENCRYPTION_KEY is not a valid Fernet key: {exc}") from exc


def encrypt_password(plaintext: str) -> str:
    """Return the ciphertext for `plaintext` as a UTF-8 string."""
    if not plaintext:
        raise CredentialVaultError("Cannot encrypt empty password")
    return _fernet().encrypt(plaintext.encode('utf-8')).decode('utf-8')


def decrypt_password(ciphertext: str) -> str:
    if not ciphertext:
        raise CredentialVaultError("Cannot decrypt empty ciphertext")
    try:
        return _fernet().decrypt(ciphertext.encode('utf-8')).decode('utf-8')
    except InvalidToken as exc:
        raise CredentialVaultError(
            "Decryption failed — is CR_ENCRYPTION_KEY the same key used to encrypt?"
        ) from exc
