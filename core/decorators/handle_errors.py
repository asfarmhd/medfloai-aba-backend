"""
View-level error wrapper.

Wraps a view so any uncaught exception is returned as the standard error
envelope (`{ success: false, error: {...} }`) instead of a raw Django 500 page.
"""
from __future__ import annotations

import functools
import logging

from django.core.exceptions import PermissionDenied
from django.http import Http404
from rest_framework import status

from core.responses import build_error


logger = logging.getLogger(__name__)


def handle_errors(view_func):
    @functools.wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        try:
            return view_func(request, *args, **kwargs)
        except PermissionDenied as exc:
            return build_error(str(exc) or 'Permission denied', status_code=status.HTTP_403_FORBIDDEN)
        except Http404 as exc:
            return build_error(str(exc) or 'Not found', status_code=status.HTTP_404_NOT_FOUND)
        except Exception as exc:
            logger.exception('Unhandled exception in view %s', view_func.__name__)
            return build_error(
                f'Internal server error: {exc.__class__.__name__}',
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
    return _wrapped
