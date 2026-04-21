"""
Storage adapter ABC.

The payloads we care about are small JSON documents (Playwright storage_state
blobs, roughly 50-300 KB each). Keys are caller-chosen strings; the adapter
decides where they live.

Design goal: make the Phase-2 swap to GCS a drop-in — same interface, different
implementation.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime


class SessionStorageAdapter(ABC):
    """Minimal CRUD over opaque JSON blobs addressed by string key."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Whether a blob exists at `key`."""

    @abstractmethod
    def read(self, key: str) -> dict | None:
        """Return the decoded JSON blob at `key`, or None if missing."""

    @abstractmethod
    def write(self, key: str, payload: dict) -> str:
        """Write `payload` to `key`. Return the stored path/URI."""

    @abstractmethod
    def delete(self, key: str) -> None:
        """Remove the blob at `key`. No-op if it doesn't exist."""

    @abstractmethod
    def mtime(self, key: str) -> datetime | None:
        """Return the last-modified time of `key` (aware UTC) or None."""
