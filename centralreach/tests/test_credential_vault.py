"""
Fernet encrypt/decrypt roundtrip, with no DB involvement.
"""
from __future__ import annotations

import pytest
from cryptography.fernet import Fernet
from django.test import override_settings

from centralreach.services.credential_vault import (
    CredentialVaultError,
    decrypt_password,
    encrypt_password,
)


FRESH_KEY = Fernet.generate_key().decode()


@override_settings(CR_ENCRYPTION_KEY=FRESH_KEY)
def test_roundtrip_encrypt_decrypt():
    ct = encrypt_password('hunter2')
    assert ct != 'hunter2'
    assert decrypt_password(ct) == 'hunter2'


@override_settings(CR_ENCRYPTION_KEY='')
def test_missing_key_raises_clear_error():
    with pytest.raises(CredentialVaultError, match='CR_ENCRYPTION_KEY'):
        encrypt_password('whatever')


@override_settings(CR_ENCRYPTION_KEY='not-a-valid-fernet-key')
def test_bad_key_raises_clear_error():
    with pytest.raises(CredentialVaultError, match='not a valid Fernet key'):
        encrypt_password('whatever')


@override_settings(CR_ENCRYPTION_KEY=FRESH_KEY)
def test_wrong_key_fails_decryption():
    ct = encrypt_password('hunter2')
    # Now "rotate" the key to a different one without re-encrypting.
    new_key = Fernet.generate_key().decode()
    with override_settings(CR_ENCRYPTION_KEY=new_key):
        with pytest.raises(CredentialVaultError, match='Decryption failed'):
            decrypt_password(ct)
