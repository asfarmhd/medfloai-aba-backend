"""
Normalizer for /crxapi/internal/contacts/query (contact list).

Each row already contains enough for a minimal CentralReachClient row — we
treat this endpoint as the "create or touch" pass, then enrich with
client_basics / insurances / etc. in subsequent calls.
"""
from __future__ import annotations

from ._helpers import parse_iso_date


def normalize_client_list_row(raw: dict) -> dict:
    return {
        'cr_client_id': raw.get('id'),
        'first_name': (raw.get('firstName') or '')[:120],
        'last_name': (raw.get('lastName') or '')[:120],
        'is_active': bool(raw.get('isActive')),
        'status': (raw.get('type') or '')[:32],
        'guardian_first_name': (raw.get('guardianFirstName') or '')[:120],
        'guardian_last_name': (raw.get('guardianLastName') or '')[:120],
        # DOB isn't in this endpoint — /basics fills it in.
        'raw_basics': raw,
    }
