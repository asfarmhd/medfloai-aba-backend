"""
HTTP client for `/api/?method.name` — the legacy ServiceStack RPC surface.

Required headers (confirmed in discovery/RECIPE.md):
  - Content-Type: application/json; charset=UTF-8
  - X-Crapi-Clientsource: members-spa   (the gatekeeper)
  - X-Csrf-Token: <csrf-token cookie value>
  - X-Requested-With: XMLHttpRequest

Body must always contain `_utcOffsetMinutes`. Responses are PascalCase with
a `success` / `result` envelope.
"""
from __future__ import annotations

from typing import Any

from .base import BaseCentralReachClient, SessionExpiredError


class LegacyApiClient(BaseCentralReachClient):
    BASE = 'https://members.centralreach.com/api'
    DEFAULT_UTC_OFFSET_MINUTES = -300  # UTC-5, clinic-defaulted; override per call if needed

    def _call(self, method_name: str, body: dict) -> Any:
        url = f"{self.BASE}/?{method_name}"
        payload = {'_utcOffsetMinutes': self.DEFAULT_UTC_OFFSET_MINUTES, **body}
        headers = {
            'Content-Type': 'application/json; charset=UTF-8',
            'Accept': 'application/json, text/javascript, */*; q=0.01',
            'X-Requested-With': 'XMLHttpRequest',
            'X-Crapi-Clientsource': 'members-spa',
            'X-Csrf-Token': self._csrf_token(),
        }
        resp = self.session.post(url, json=payload, headers=headers, timeout=self.timeout)
        if resp.status_code in (401, 403):
            raise SessionExpiredError(f"{url} returned {resp.status_code}")
        # /api/ redirects unauthenticated requests to an HTML login page at 200 — guard:
        ct = (resp.headers.get('content-type') or '').lower()
        if 'json' not in ct:
            raise SessionExpiredError(
                f"{url} returned non-JSON (content-type={ct!r}) — likely a login redirect."
            )
        resp.raise_for_status()
        return self._json(resp)

    # -------------------------------------------------------------------------
    # Endpoint wrappers (discovery-verified)
    # -------------------------------------------------------------------------
    def load_authorizations_by_payor(self, cr_client_id: int) -> dict:
        """Per-payor authorization summary — the main auth data source."""
        return self._call('billingmanager.loadauthorizationspayor', {'contactId': cr_client_id})

    def load_auth(self, cr_client_id: int) -> dict:
        """Per-client authorization list."""
        return self._call('billingmanager.loadAuth', {'contactId': cr_client_id})

    def load_contact_details(self, cr_client_id: int) -> dict:
        return self._call('contacts.loadcontactdetails', {'id': cr_client_id})

    def load_contact_appointments(
        self,
        cr_client_id: int,
        *,
        start_date: str,
        end_date: str,
        page: int = 1,
        page_size: int = 50,
    ) -> dict:
        """Dates must be in the MM/DD/YYYY format CR's legacy API expects."""
        return self._call('contacts.loadcontactappointments', {
            'contactId': cr_client_id,
            'viewType': 'overview',
            'startDate': start_date,
            'endDate': end_date,
            'page': page,
            'pageSize': page_size,
        })

    def load_contact_billing_entries(
        self,
        cr_client_id: int,
        *,
        start_date: str,
        end_date: str,
        page: int = 1,
        page_size: int = 50,
    ) -> dict:
        return self._call('contacts.loadcontactbillingentries', {
            'contactId': cr_client_id,
            'viewType': 'overview',
            'startDate': start_date,
            'endDate': end_date,
            'page': page,
            'pageSize': page_size,
        })
