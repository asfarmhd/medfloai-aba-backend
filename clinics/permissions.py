"""
Clinic-membership helpers.

All API views that scope data to a clinic must confirm the caller is a member
of that clinic. Use `require_clinic_membership` inside each view; it returns
either the Clinic (on success) or raises PermissionDenied (caught by
core.decorators.handle_errors).
"""
from __future__ import annotations

from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404

from .models import Clinic, ClinicUser


def require_clinic_membership(user, clinic_id: int) -> Clinic:
    """Return the Clinic if `user` is a member, else raise PermissionDenied."""
    clinic = get_object_or_404(Clinic, pk=clinic_id, is_active=True)
    if user.is_superuser or user.is_admin:
        return clinic
    if not ClinicUser.objects.filter(user=user, clinic=clinic).exists():
        raise PermissionDenied("You are not a member of this clinic.")
    return clinic


def user_clinics_queryset(user):
    """Return a queryset of clinics the user can access."""
    if user.is_superuser or user.is_admin:
        return Clinic.objects.filter(is_active=True)
    return Clinic.objects.filter(
        is_active=True,
        memberships__user=user,
    ).distinct()
