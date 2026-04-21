"""
Firebase Admin SDK initialization.

Imported for its side effect: initializes the default Firebase app exactly once
using the service-account credentials at FIREBASE_CREDENTIALS_PATH.

Mirrors g:/medfloai-Backend/core/firebase.py but loads the creds path from
Django settings rather than hardcoding a filename — so this repo's Firebase
project is swappable per environment via env var.
"""
from __future__ import annotations

import os

import certifi
import firebase_admin
from firebase_admin import credentials

from django.conf import settings


# -----------------------------------------------------------------------------
# SSL certificate configuration (important on Windows).
# -----------------------------------------------------------------------------
try:
    cert_path = certifi.where()
    os.environ['REQUESTS_CA_BUNDLE'] = cert_path
    os.environ['SSL_CERT_FILE'] = cert_path
    os.environ['CURL_CA_BUNDLE'] = cert_path

    import urllib3
    if hasattr(urllib3.util.ssl_, 'DEFAULT_CA_BUNDLE_PATH'):
        urllib3.util.ssl_.DEFAULT_CA_BUNDLE_PATH = cert_path
except Exception as e:  # pragma: no cover
    print(f"Warning: Could not configure SSL certificates: {e}")


# -----------------------------------------------------------------------------
# Initialise the default app exactly once.
# -----------------------------------------------------------------------------
if not firebase_admin._apps:
    cred_path = settings.FIREBASE_CREDENTIALS_PATH
    if cred_path and os.path.exists(cred_path):
        cred = credentials.Certificate(cred_path)
        firebase_admin.initialize_app(cred)
    else:
        # In Phase 1 the creds file may not exist yet. Import-time errors would
        # block `manage.py check`, so we defer the failure to the first auth call.
        # The @verify_token decorator surfaces a clear 500 with a hint.
        print(
            f"[firebase] credentials file not found at {cred_path!r}; "
            f"Firebase auth will fail until it is provided."
        )
