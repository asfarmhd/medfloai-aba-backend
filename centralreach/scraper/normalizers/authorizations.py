"""
Normalizer for /api/?billingmanager.loadauthorizationspayor.

Response: { "payors": [ {...}, ... ], "result": "OK", ... }
Per-payor rows use PascalCase + camelCase mix:
    Id, PayorName, clients,
    authUnits, authUnitsRem, authUnitsWkd,
    authHours, authHoursRem, authHoursWkd,
    authAmount, authAmountRem, authAmountWkd,
    authWeeks, authMonths, ...
"""
from __future__ import annotations

from ._helpers import parse_decimal


def normalize_authorization_summary_rows(raw: dict) -> list[dict]:
    payors = raw.get('payors') or []
    # Filter out rows that look like aggregate totals (PayorName missing).
    return [_one(p) for p in payors if p.get('PayorName')]


def _one(p: dict) -> dict:
    return {
        'cr_payor_id': p.get('Id'),
        'payor_name': (p.get('PayorName') or '')[:200],
        'units_authorized': parse_decimal(p.get('authUnits')),
        'units_used': parse_decimal(p.get('authUnitsWkd')),
        'units_remaining': parse_decimal(p.get('authUnitsRem')),
        'hours_authorized': parse_decimal(p.get('authHours')),
        'hours_remaining': parse_decimal(p.get('authHoursRem')),
        'amount_authorized': parse_decimal(p.get('authAmount')),
        'amount_remaining': parse_decimal(p.get('authAmountRem')),
        'weeks': parse_decimal(p.get('authWeeks')),
        'months': parse_decimal(p.get('authMonths')),
        'raw': p,
    }
