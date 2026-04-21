"""
Shared base for CR HTTP clients.

Both /crxapi/* and /api/?method.name are hit from the same authenticated
session. The base class handles cookie hydration from a Playwright
storage_state dict; subclasses add the endpoint-family-specific headers and
body shape.
"""
from __future__ import annotations

from typing import Any

import requests


class CentralReachApiError(Exception):
    """Generic CR HTTP failure."""


class SessionExpiredError(CentralReachApiError):
    """CR responded in a way that means our session cookies are no longer
    valid (401 on /crxapi/, HTML redirect to login on /api/, etc.).

    The sync orchestrator catches this and marks the clinic's CentralReachSession
    invalid so the next run forces a fresh Playwright login.
    """


class BaseCentralReachClient:
    USER_AGENT = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
    )

    def __init__(self, storage_state: dict, *, timeout: float = 30.0):
        self.session = self._session_from_storage_state(storage_state)
        self.timeout = timeout

    @classmethod
    def _session_from_storage_state(cls, storage_state: dict) -> requests.Session:
        """Create a requests.Session pre-populated with CR cookies.

        storage_state is the dict returned by Playwright's context.storage_state():
            { "cookies": [ { name, value, domain, path, ... }, ... ],
              "origins": [...localStorage buckets...] }
        """
        s = requests.Session()
        s.headers.update({
            'User-Agent': cls.USER_AGENT,
            'Accept': 'application/json',
            'Accept-Language': 'en-US,en;q=0.9',
            'Origin': 'https://members.centralreach.com',
            'Referer': 'https://members.centralreach.com/',
        })
        for cookie in storage_state.get('cookies') or []:
            s.cookies.set(
                name=cookie['name'],
                value=cookie['value'],
                domain=cookie.get('domain') or '.centralreach.com',
                path=cookie.get('path') or '/',
            )
        # CR now enforces X-Csrf-Token on /crxapi/* (not just /api/?method.name).
        # The header value is the plain `csrf-token` cookie. Send it on every
        # request by default — legacy-api still sets the header per-call too,
        # but having it here makes crxapi work without per-endpoint plumbing.
        csrf = s.cookies.get('csrf-token', '') or ''
        if csrf:
            s.headers['X-Csrf-Token'] = csrf
        return s

    # -- Helpers ---------------------------------------------------------------
    def _csrf_token(self) -> str:
        """The X-Csrf-Token legacy /api/ calls require is the plain value of
        the `csrf-token` cookie at request time.
        """
        return self.session.cookies.get('csrf-token', '') or ''

    def _json(self, resp: requests.Response) -> Any:
        ct = (resp.headers.get('content-type') or '').lower()
        if 'json' not in ct:
            raise SessionExpiredError(
                f"Expected JSON from {resp.url} but got content-type={ct!r} "
                f"(status={resp.status_code}). Session is probably stale."
            )
        try:
            return resp.json()
        except ValueError as exc:
            raise CentralReachApiError(f"Malformed JSON from {resp.url}: {exc}") from exc
