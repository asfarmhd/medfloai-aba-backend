"""
Shared parsing helpers.

CR returns dates in a mix of formats (ISO strings, MM/DD/YYYY, separate
day/month/year fields, or empty strings). These helpers are defensive —
they accept missing / malformed values and return None rather than raising.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation


def parse_iso_date(value) -> date | None:
    if not value:
        return None
    try:
        # Common ISO shapes: "2026-04-01", "2026-04-01T00:00:00.0000000Z"
        s = str(value).strip()
        if 'T' in s:
            s = s.split('T', 1)[0]
        return datetime.strptime(s, '%Y-%m-%d').date()
    except (ValueError, TypeError):
        return None


def parse_us_date(value) -> date | None:
    """Parses MM/DD/YYYY (CR's legacy /api/ format)."""
    if not value:
        return None
    try:
        return datetime.strptime(str(value).strip(), '%m/%d/%Y').date()
    except (ValueError, TypeError):
        return None


def parse_dmy_parts(day, month, year) -> date | None:
    """CR /basics splits DOB into day/month/year strings."""
    try:
        d, m, y = int(day), int(month), int(year)
        return date(y, m, d)
    except (ValueError, TypeError):
        return None


def parse_decimal(value) -> Decimal | None:
    if value is None or value == '':
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None


def parse_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def parse_datetime(value) -> datetime | None:
    if not value:
        return None
    s = str(value).strip()
    # CR uses a few shapes — try them in order.
    for fmt in ('%Y-%m-%dT%H:%M:%S.%f%z', '%Y-%m-%dT%H:%M:%S%z', '%Y-%m-%dT%H:%M:%S', '%m/%d/%Y %H:%M', '%m/%d/%Y'):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def first(*values):
    """Return the first truthy value. Useful for camelCase/PascalCase key variants."""
    for v in values:
        if v not in (None, ''):
            return v
    return None
