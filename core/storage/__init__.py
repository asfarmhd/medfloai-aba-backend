"""
Pluggable storage adapters for opaque session payloads (Playwright
storage_state JSON + cookie jar). Selected by settings.SESSION_STORAGE_BACKEND:

    "local"  → core.storage.local_fs.LocalFileSystemAdapter   (Phase 1)
    "gcs"    → core.storage.gcs.GCSAdapter                    (Phase 2 stub)
"""
from __future__ import annotations

from django.conf import settings

from .base import SessionStorageAdapter
from .local_fs import LocalFileSystemAdapter


def get_session_storage_adapter() -> SessionStorageAdapter:
    """Return the adapter instance configured by SESSION_STORAGE_BACKEND."""
    backend = (settings.SESSION_STORAGE_BACKEND or 'local').lower()
    if backend == 'local':
        return LocalFileSystemAdapter()
    if backend == 'gcs':
        from .gcs import GCSAdapter  # lazy — GCS libs optional at install time
        return GCSAdapter()
    raise ValueError(f"Unknown SESSION_STORAGE_BACKEND={backend!r}")


__all__ = ['SessionStorageAdapter', 'LocalFileSystemAdapter', 'get_session_storage_adapter']
