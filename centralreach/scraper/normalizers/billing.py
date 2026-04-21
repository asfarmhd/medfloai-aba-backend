"""
Normalizer for /api/?contacts.loadcontactbillingentries.
"""
from __future__ import annotations

from ._helpers import first, parse_decimal, parse_us_date


def normalize_billing_entry_rows(raw: dict) -> list[dict]:
    items = raw.get('items') or []
    return [_one(e) for e in items]


def _one(e: dict) -> dict:
    return {
        'cr_entry_id': first(e.get('Id'), e.get('id')),
        'service_date': parse_us_date(first(e.get('ServiceDate'), e.get('serviceDate'), e.get('Date'))),
        'service_code': (first(e.get('ServiceCode'), e.get('serviceCode'), e.get('Code')) or '')[:40],
        'units': parse_decimal(first(e.get('Units'), e.get('units'))),
        'amount': parse_decimal(first(e.get('Amount'), e.get('amount'))),
        'claim_status': (first(e.get('ClaimStatus'), e.get('claimStatus'), e.get('Status')) or '')[:40],
        'raw': e,
    }
