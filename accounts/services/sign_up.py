"""
Sign-up service — called on first Firebase login.

Idempotent: if a User with the given Firebase uid or email already exists, we
update its profile fields instead of creating a duplicate. This matches the
main backend's behaviour (see g:/medfloai-Backend/admin2/views/sign_up.py).
"""
from __future__ import annotations

from dataclasses import dataclass

from django.db import transaction

from accounts.models import User


@dataclass
class SignUpResult:
    user: User
    created: bool


@transaction.atomic
def upsert_user_from_firebase(
    *,
    email: str,
    uid: str,
    first_name: str = '',
    last_name: str = '',
    phone: str = '',
) -> SignUpResult:
    """Create or update a User keyed on Firebase `uid` (preferred) or `email`."""
    email = email.strip().lower()

    user = User.objects.filter(uid=uid).first() if uid else None
    if user is None:
        user = User.objects.filter(email__iexact=email).first()

    created = False
    if user is None:
        user = User.objects.create_user(
            email=email,
            uid=uid,
            first_name=first_name,
            last_name=last_name,
            phone_number=phone,
        )
        created = True
    else:
        # Backfill uid if the record predated Firebase sign-up (e.g., seeded admin).
        if not user.uid and uid:
            user.uid = uid
        if first_name and not user.first_name:
            user.first_name = first_name
        if last_name and not user.last_name:
            user.last_name = last_name
        if phone and not user.phone_number:
            user.phone_number = phone
        user.save()

    return SignUpResult(user=user, created=created)
