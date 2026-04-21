"""
Normalizer for /api/?contacts.loadcontactappointments.

Response: { "items": [ {...}, ... ], ... }
"""
from __future__ import annotations

from ._helpers import first, parse_datetime


def normalize_appointment_rows(raw: dict) -> list[dict]:
    items = raw.get('items') or []
    return [_one(a) for a in items]


def _one(a: dict) -> dict:
    start_raw = first(a.get('StartDateTime'), a.get('startDateTime'), a.get('start'))
    end_raw = first(a.get('EndDateTime'), a.get('endDateTime'), a.get('end'))
    return {
        'cr_appointment_id': first(a.get('Id'), a.get('id')),
        'start_at': parse_datetime(start_raw),
        'end_at': parse_datetime(end_raw),
        'status': (first(a.get('Status'), a.get('status')) or '')[:40],
        'service_code': (first(a.get('ServiceCode'), a.get('serviceCode'), a.get('Code')) or '')[:40],
        'provider_name': (first(a.get('ProviderName'), a.get('providerName'), a.get('resourceName')) or '')[:200],
        'raw': a,
    }
