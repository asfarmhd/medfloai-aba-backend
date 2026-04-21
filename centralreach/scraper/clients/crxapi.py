"""
HTTP client for `/crxapi/*` — the modern REST-ish surface.

ServiceStack cookie auth alone is sufficient for these endpoints (see
discovery/RECIPE.md). Payloads are JSON, responses are camelCase.
"""
from __future__ import annotations

from typing import Any

from .base import BaseCentralReachClient, SessionExpiredError


class CrxApiClient(BaseCentralReachClient):
    BASE = 'https://members.centralreach.com/crxapi'

    # -------------------------------------------------------------------------
    # Raw HTTP
    # -------------------------------------------------------------------------
    def _get(self, path: str, **kwargs) -> Any:
        url = f"{self.BASE}{path}"
        resp = self.session.get(url, timeout=self.timeout, **kwargs)
        if resp.status_code in (401, 403):
            raise SessionExpiredError(f"{url} returned {resp.status_code}")
        resp.raise_for_status()
        return self._json(resp)

    def _post(self, path: str, json_body: dict, **kwargs) -> Any:
        url = f"{self.BASE}{path}"
        resp = self.session.post(
            url,
            json=json_body,
            headers={'Content-Type': 'application/json', 'Accept': 'application/json'},
            timeout=self.timeout,
            **kwargs,
        )
        if resp.status_code in (401, 403):
            raise SessionExpiredError(f"{url} returned {resp.status_code}")
        resp.raise_for_status()
        return self._json(resp)

    # -------------------------------------------------------------------------
    # Endpoint wrappers (one per discovery-verified endpoint)
    # -------------------------------------------------------------------------
    def list_clients(self, *, page: int = 1, page_size: int = 200, search: str = '') -> dict:
        """POST /crxapi/internal/contacts/query — returns {items: [...], ...}."""
        body = {'filter': 'clients', 'page': page, 'pageSize': page_size}
        if search:
            body['search'] = search
        return self._post('/internal/contacts/query', body)

    def client_basics(self, cr_client_id: int) -> dict:
        """GET /crxapi/contacts/{id}/basics."""
        return self._get(f'/contacts/{cr_client_id}/basics')

    def client_insurances(self, cr_client_id: int) -> dict:
        return self._get(f'/contacts/{cr_client_id}/insurances')

    def client_metadata(self, cr_client_id: int) -> dict:
        return self._get(f'/contacts/{cr_client_id}/metadata')

    def client_care_team(self, cr_client_id: int) -> dict:
        return self._get(f'/care/{cr_client_id}/members')

    def client_additional_contacts(self, cr_client_id: int) -> dict:
        return self._get(f'/contacts/{cr_client_id}/additional-contacts?contactId={cr_client_id}')
