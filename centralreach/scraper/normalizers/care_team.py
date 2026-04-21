"""
Normalizer for /crxapi/care/{id}/members.

Response: { "members": [ {...}, ... ] }
"""
from __future__ import annotations


def normalize_care_team_rows(raw: dict) -> list[dict]:
    members = raw.get('members') or []
    return [_one(m) for m in members]


def _one(m: dict) -> dict:
    return {
        'cr_user_id': m.get('userId') or m.get('id'),
        'name': (m.get('name') or m.get('fullName') or '')[:200],
        'role': (m.get('role') or m.get('roleName') or '')[:80],
        'email': (m.get('email') or '')[:254],
        'raw': m,
    }
