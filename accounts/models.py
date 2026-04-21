"""
User model — trimmed ABA-essentials analog of admin2.User.

Authentication happens via Firebase ID tokens (see core.decorators.token_auth).
Local passwords are always unusable; `uid` is the Firebase UID used for lookup
on every authenticated request.

Intentionally omitted (kept in main backend but not needed here):
  - PCC customer key / secret
  - staff_category choices (owner/developer/manager/...)
  - subscription flags
  - custom-signature fields
  - TOTP MFA lock

Add them back in Phase 2+ only when a concrete feature needs them.
"""
from __future__ import annotations

from django.contrib.auth.models import AbstractBaseUser, Group, Permission, PermissionsMixin
from django.db import models
from django.utils import timezone

from .managers import UserManager


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100, blank=True)
    phone_number = models.CharField(max_length=40, blank=True)

    # Firebase UID — populated on first sign-up.
    uid = models.CharField(max_length=128, unique=True, blank=True, null=True)

    # Status flags.
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_admin = models.BooleanField(
        default=False,
        help_text="Product-level admin flag (distinct from Django's is_superuser).",
    )

    # Activity tracking (used by verify_token to passively update).
    date_joined = models.DateTimeField(auto_now_add=True)
    last_activity_at = models.DateTimeField(
        default=timezone.now,
        help_text="Last authenticated API activity timestamp (UTC).",
    )

    # Avoid field-name clashes with the default auth.User.
    groups = models.ManyToManyField(
        Group,
        related_name='custom_user_set',
        blank=True,
        help_text='The groups this user belongs to.',
        verbose_name='groups',
    )
    user_permissions = models.ManyToManyField(
        Permission,
        related_name='custom_user_permissions_set',
        blank=True,
        help_text='Specific permissions for this user.',
        verbose_name='user permissions',
    )

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS: list[str] = []

    class Meta:
        db_table = 'accounts_user'
        ordering = ['-date_joined']

    def get_full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    def get_short_name(self) -> str:
        return self.first_name or self.email

    def __str__(self) -> str:
        return self.email
