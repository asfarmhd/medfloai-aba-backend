"""
SessionManager — bridges CentralReachSession (DB row) and the storage adapter.

Responsibilities:
  - Given a Clinic, return a valid Playwright storage_state dict or raise
    `SessionExpired` if it's missing / past TTL / marked invalid.
  - Persist a freshly-captured storage_state under the adapter's key for the
    clinic, updating the DB row accordingly.
  - Invalidate the session when an API client detects a 401 / redirect-to-login.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Optional

from django.conf import settings
from django.utils import timezone

from core.storage import SessionStorageAdapter, get_session_storage_adapter

from clinics.models import Clinic
from centralreach.models import CentralReachSession


class SessionExpired(Exception):
    """Raised when a clinic has no valid CR session and needs a fresh login."""


@dataclass
class SessionPayload:
    storage_state: dict
    captured_at: object  # datetime
    cookies_count: int


def _storage_key(clinic: Clinic) -> str:
    # Keys are relative to the adapter's root (MEDIA_ROOT/cr_sessions).
    # Do not re-include the "cr_sessions" prefix — the adapter adds it.
    return f"{clinic.pk}/storage_state.json"


class SessionManager:
    def __init__(self, adapter: Optional[SessionStorageAdapter] = None):
        self.adapter = adapter or get_session_storage_adapter()

    # -------------------------------------------------------------------------
    # Reads
    # -------------------------------------------------------------------------
    def get_valid_storage_state(self, clinic: Clinic) -> dict:
        """Return a storage_state dict or raise SessionExpired."""
        session = getattr(clinic, 'cr_session', None)
        if session is None:
            raise SessionExpired(f"No CR session recorded for clinic {clinic.pk}")
        if not session.is_valid:
            raise SessionExpired(f"CR session for clinic {clinic.pk} marked invalid")
        if timezone.now() >= session.expires_at:
            raise SessionExpired(f"CR session for clinic {clinic.pk} past expiry {session.expires_at:%Y-%m-%d}")
        state = self.adapter.read(session.storage_key)
        if state is None:
            raise SessionExpired(
                f"CR session blob for clinic {clinic.pk} missing at key {session.storage_key!r}"
            )
        return state

    def has_valid_session(self, clinic: Clinic) -> bool:
        try:
            self.get_valid_storage_state(clinic)
            return True
        except SessionExpired:
            return False

    # -------------------------------------------------------------------------
    # Writes
    # -------------------------------------------------------------------------
    def save_storage_state(self, clinic: Clinic, storage_state: dict) -> CentralReachSession:
        """Persist `storage_state` and return the updated DB row."""
        key = _storage_key(clinic)
        self.adapter.write(key, storage_state)

        captured_at = timezone.now()
        expires_at = captured_at + timedelta(days=settings.CR_SESSION_TTL_DAYS)
        cookies_count = len(storage_state.get('cookies') or [])

        session, _ = CentralReachSession.objects.update_or_create(
            clinic=clinic,
            defaults={
                'storage_key': key,
                'captured_at': captured_at,
                'expires_at': expires_at,
                'cookies_count': cookies_count,
                'is_valid': True,
            },
        )
        return session

    def mark_invalid(self, clinic: Clinic) -> None:
        """Mark the clinic's current session invalid (forces re-login next run)."""
        CentralReachSession.objects.filter(clinic=clinic).update(is_valid=False)
