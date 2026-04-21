"""
Firebase token auth decorators.

Adapted from g:/medfloai-Backend/core/decorators/token_auth.py. Keeps the same
contract — `Authorization: Token <firebase_id_token>` — so the frontend works
unchanged, but drops nursing-home-specific bits (FacilityUser passive-delete,
TOTP lock) that don't apply here.

Two flavours:
  @verify_token()         for sync DRF views
  @verify_token_async()   for async DRF views

Attaches the resolved User to `request.user` before invoking the view.
"""
from __future__ import annotations

import functools
from datetime import timedelta

from asgiref.sync import sync_to_async
from django.contrib.auth import get_user_model
from django.utils import timezone
from firebase_admin import auth as firebase_auth
from rest_framework import status

from core.responses import build_error

# Triggers Firebase Admin SDK init as a side effect.
from core import firebase  # noqa: F401


ACTIVITY_UPDATE_WINDOW = timedelta(hours=2)


def _update_last_activity_if_needed(user) -> None:
    """Update `last_activity_at` at most once every couple of hours.

    The User model is expected to have a `last_activity_at` field (we add it
    in accounts.models.User). If it doesn't, this is a no-op.
    """
    if not hasattr(user, 'last_activity_at'):
        return
    now = timezone.now()
    if user.last_activity_at is None or now - user.last_activity_at >= ACTIVITY_UPDATE_WINDOW:
        user.last_activity_at = now
        user.save(update_fields=['last_activity_at'])


def _parse_token_header(auth_header: str | None) -> tuple[str | None, str | None]:
    """Return (token_value, error_detail). Either value or error — never both."""
    if not auth_header:
        return None, 'Authorization header missing'
    parts = auth_header.split()
    if len(parts) != 2:
        return None, 'Invalid Authorization header format'
    token_type, key = parts
    if token_type.lower() != 'token':
        return None, 'Invalid Authorization header format (expected: Token <id_token>)'
    return key, None


def _resolve_user_from_token(id_token: str):
    """Verify Firebase ID token and look up the local User.

    Raises ValueError with a user-facing message on any failure.
    """
    User = get_user_model()
    try:
        decoded = firebase_auth.verify_id_token(id_token)
    except firebase_auth.InvalidIdTokenError as exc:
        raise ValueError('Invalid Firebase token') from exc
    except Exception as exc:
        raise ValueError(f'Token verification failed: {exc}') from exc

    uid = decoded.get('uid')
    if not uid:
        raise ValueError('Firebase token missing uid claim')

    try:
        return User.objects.get(uid=uid)
    except User.DoesNotExist as exc:
        raise ValueError('User with given Firebase UID not found') from exc


# =============================================================================
# SYNC
# =============================================================================

def verify_token():
    """Decorator for SYNC DRF views."""
    def decorator(view_func):
        @functools.wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            token_value, err = _parse_token_header(request.headers.get('Authorization'))
            if err:
                return build_error(err, status_code=status.HTTP_401_UNAUTHORIZED)
            try:
                user = _resolve_user_from_token(token_value)
            except ValueError as exc:
                return build_error(str(exc), status_code=status.HTTP_401_UNAUTHORIZED)

            request.user = user
            _update_last_activity_if_needed(user)
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


# =============================================================================
# ASYNC
# =============================================================================

def verify_token_async():
    """Decorator for ASYNC DRF views."""
    _resolve_async = sync_to_async(_resolve_user_from_token, thread_sensitive=False)
    _touch_async = sync_to_async(_update_last_activity_if_needed, thread_sensitive=False)

    def decorator(view_func):
        @functools.wraps(view_func)
        async def _wrapped(request, *args, **kwargs):
            token_value, err = _parse_token_header(request.headers.get('Authorization'))
            if err:
                return build_error(err, status_code=status.HTTP_401_UNAUTHORIZED)
            try:
                user = await _resolve_async(token_value)
            except ValueError as exc:
                return build_error(str(exc), status_code=status.HTTP_401_UNAUTHORIZED)

            request.user = user
            await _touch_async(user)
            return await view_func(request, *args, **kwargs)
        return _wrapped
    return decorator
