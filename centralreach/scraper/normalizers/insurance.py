"""
Normalizer for /crxapi/contacts/{id}/insurances.

Response: { "insurances": [ {...}, ... ] }
"""
from __future__ import annotations

from ._helpers import parse_iso_date


def normalize_insurance_rows(raw: dict) -> list[dict]:
    rows = raw.get('insurances') or []
    return [_one(x) for x in rows]


def _one(x: dict) -> dict:
    return {
        'cr_insurance_id': x.get('id'),
        'payer_name': (x.get('insuranceCompany') or x.get('label') or '')[:200],
        'policy_number': (x.get('policyId') or '')[:100],
        'group_number': (x.get('groupNumber') or '')[:100],
        'plan_type': (x.get('insurancePlan') or '')[:100],
        'is_primary': bool(x.get('selected') == '*' or x.get('isPrimary')),
        'auth_exists': bool(x.get('hasAuthorization') == '*'),
        'effective_date': parse_iso_date(x.get('coverageFrom')),
        'term_date': parse_iso_date(x.get('coverageTo')),
        'verification_status': (x.get('lastVerificationStatusInfo') or '')[:60],
        'raw': x,
    }
