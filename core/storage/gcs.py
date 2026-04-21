"""
Google Cloud Storage adapter.

Stub only in Phase 1 — the local adapter is wired up by default. When we're
ready to deploy to Cloud Run, set SESSION_STORAGE_BACKEND=gcs and implement
this class following the pattern in
g:/medfloai-Backend/scrapers/services/tasks_v2/epic_bmc/context_management.py.
"""
from __future__ import annotations

from datetime import datetime

from .base import SessionStorageAdapter


class GCSAdapter(SessionStorageAdapter):
    def __init__(self, *args, **kwargs):
        raise NotImplementedError(
            "GCSAdapter is a Phase 2 deliverable. "
            "Set SESSION_STORAGE_BACKEND=local for now."
        )

    def exists(self, key: str) -> bool:
        raise NotImplementedError

    def read(self, key: str) -> dict | None:
        raise NotImplementedError

    def write(self, key: str, payload: dict) -> str:
        raise NotImplementedError

    def delete(self, key: str) -> None:
        raise NotImplementedError

    def mtime(self, key: str) -> datetime | None:
        raise NotImplementedError
