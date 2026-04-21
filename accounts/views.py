"""
POST /api/admin/sign-up/ — first-login sync from the frontend.

Sign-up is the chicken-and-egg endpoint: the user doesn't exist yet locally,
so we can't use `@verify_token()` (which requires a DB User row). Instead we
verify the Firebase ID token directly here, then create/update the User.

Path matches the main backend so the medflo frontend works unchanged.
"""
from __future__ import annotations

from firebase_admin import auth as firebase_auth
from rest_framework import status
from rest_framework.views import APIView

from clinics.permissions import user_clinics_queryset
from clinics.serializers import ClinicSerializer
from core import firebase  # noqa: F401 — triggers Firebase Admin SDK init
from core.decorators import handle_errors
from core.responses import build_error, build_response

from .serializers import SignUpSerializer, UserSerializer
from .services.sign_up import upsert_user_from_firebase


def _verify_firebase_token(request) -> tuple[dict | None, str | None]:
    """Return (decoded_claims, error_detail). Either claims or error."""
    auth_header = request.headers.get('Authorization')
    if not auth_header:
        return None, 'Authorization header missing'
    parts = auth_header.split()
    if len(parts) != 2 or parts[0].lower() != 'token':
        return None, 'Invalid Authorization header format (expected: Token <id_token>)'
    try:
        decoded = firebase_auth.verify_id_token(parts[1])
        return decoded, None
    except firebase_auth.InvalidIdTokenError:
        return None, 'Invalid Firebase token'
    except Exception as exc:
        return None, f'Token verification failed: {exc}'


class SignUpView(APIView):
    """Firebase-authenticated sign-up. Idempotent — safe to call on every login."""

    @handle_errors
    def post(self, request, *args, **kwargs):
        # 1. Validate Firebase token.
        claims, err = _verify_firebase_token(request)
        if err:
            return build_error(err, status_code=status.HTTP_401_UNAUTHORIZED)

        # 2. Validate body shape.
        serializer = SignUpSerializer(data=request.data)
        if not serializer.is_valid():
            return build_error(
                'Invalid sign-up payload',
                status_code=status.HTTP_400_BAD_REQUEST,
                extra={'fields': serializer.errors},
            )

        # 3. The uid in the body must match the uid the Firebase token authorises
        #    for — prevents a user from spoofing someone else's uid.
        body_uid = serializer.validated_data['uid']
        token_uid = claims.get('uid')
        if not token_uid or body_uid != token_uid:
            return build_error(
                'Firebase uid mismatch between token and body',
                status_code=status.HTTP_403_FORBIDDEN,
            )

        # 4. Upsert locally.
        result = upsert_user_from_firebase(
            email=serializer.validated_data['email'],
            uid=body_uid,
            first_name=serializer.validated_data.get('first_name', ''),
            last_name=serializer.validated_data.get('last_name', ''),
            phone=serializer.validated_data.get('phone', ''),
        )

        # 5. Load the user's clinics for post-login state in the frontend.
        clinics_qs = user_clinics_queryset(result.user).select_related('organization')

        return build_response(
            {
                'user': UserSerializer(result.user).data,
                'clinics': ClinicSerializer(clinics_qs, many=True).data,
                'created': result.created,
            },
            status_code=status.HTTP_201_CREATED if result.created else status.HTTP_200_OK,
        )
