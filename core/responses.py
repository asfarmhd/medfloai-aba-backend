"""
Uniform API response envelope.

Matches the shape the medflo frontend expects (see
g:/medflo/src/functions/apiStructures/masterRequest.js):

    { "success": true,  ...data, "pagination": { ... } }
    { "success": false, "error": { "detail": "..." } }
"""
from __future__ import annotations

from typing import Any, Mapping

from rest_framework import status
from rest_framework.response import Response


def build_response(
    data: Mapping[str, Any] | None = None,
    *,
    pagination: Mapping[str, Any] | None = None,
    status_code: int = status.HTTP_200_OK,
) -> Response:
    """Return a successful JSON response in the standard envelope."""
    payload: dict[str, Any] = {'success': True}
    if data:
        payload.update(dict(data))
    if pagination is not None:
        payload['pagination'] = dict(pagination)
    return Response(payload, status=status_code)


def build_error(
    detail: str,
    *,
    status_code: int = status.HTTP_400_BAD_REQUEST,
    code: str | None = None,
    extra: Mapping[str, Any] | None = None,
) -> Response:
    """Return an error JSON response in the standard envelope."""
    error_body: dict[str, Any] = {'detail': detail}
    if code:
        error_body['code'] = code
    if extra:
        error_body.update(dict(extra))
    return Response({'success': False, 'error': error_body}, status=status_code)
