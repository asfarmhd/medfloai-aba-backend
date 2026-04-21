"""
Local filesystem adapter for session storage.

Blobs live under MEDIA_ROOT / "cr_sessions" / <key>. The key is a forward-slash
separated string; the adapter maps it to a path and creates parent directories
lazily.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings

from .base import SessionStorageAdapter


class LocalFileSystemAdapter(SessionStorageAdapter):
    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root else Path(settings.MEDIA_ROOT) / 'cr_sessions'

    def _path(self, key: str) -> Path:
        # Disallow path traversal outside the root.
        if '..' in key.split('/'):
            raise ValueError(f"Invalid storage key: {key!r}")
        p = self.root / key
        return p

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def read(self, key: str) -> dict | None:
        p = self._path(key)
        if not p.is_file():
            return None
        with p.open('r', encoding='utf-8') as f:
            return json.load(f)

    def write(self, key: str, payload: dict) -> str:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        # Atomic write: write to .tmp then rename.
        tmp = p.with_suffix(p.suffix + '.tmp')
        with tmp.open('w', encoding='utf-8') as f:
            json.dump(payload, f)
        os.replace(tmp, p)
        return str(p)

    def delete(self, key: str) -> None:
        p = self._path(key)
        try:
            p.unlink()
        except FileNotFoundError:
            pass

    def mtime(self, key: str) -> datetime | None:
        p = self._path(key)
        if not p.is_file():
            return None
        ts = p.stat().st_mtime
        return datetime.fromtimestamp(ts, tz=timezone.utc)
