"""
Normalizer for /crxapi/contacts/{id}/basics.

Response shape:
  { "contactBasics": { firstName, lastName, birthDateDay/Month/Year,
                       gender, guardianFirstName, guardianLastName,
                       phoneCell, phoneHome, email, ... },
    "result": "OK", ... }
"""
from __future__ import annotations

from ._helpers import parse_dmy_parts


def normalize_client_basics(raw: dict) -> dict:
    basics = raw.get('contactBasics') or {}
    return {
        'first_name': (basics.get('firstName') or '')[:120],
        'last_name': (basics.get('lastName') or '')[:120],
        'dob': parse_dmy_parts(
            basics.get('birthDateDay'),
            basics.get('birthDateMonth'),
            basics.get('birthDateYear'),
        ),
        'gender': (basics.get('gender') or '')[:32],
        'guardian_first_name': (basics.get('guardianFirstName') or '')[:120],
        'guardian_last_name': (basics.get('guardianLastName') or '')[:120],
        # CR frequently misuses the `email` field on the client record
        # (stores an address there instead). We keep it in raw_basics so
        # the UI can show the real value while treating the structured
        # guardian_email (from additional_contacts in Phase 2) as canonical.
        'guardian_phone': (basics.get('phoneCell') or basics.get('phoneHome') or '')[:40],
        'is_active': bool(basics.get('isActive')),
        'raw_basics': raw,
    }
