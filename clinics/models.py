"""
Multi-tenant models.

An Organization owns one or more Clinics. Users are linked to specific
Clinics (not Organizations) via ClinicUser — so a user's permissions are
always clinic-scoped, matching the main backend's Facility/FacilityUser
pattern.

Each Clinic carries its own background-sync config (sync_schedule_cron,
sync_enabled, last_synced_at) so the `run_scheduler` management command
can pick up due clinics without any separate config store.
"""
from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils.text import slugify


class TimestampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Organization(TimestampedModel):
    name = models.CharField(max_length=200, unique=True)
    slug = models.SlugField(max_length=220, unique=True, blank=True)

    class Meta:
        db_table = 'clinics_organization'
        ordering = ['name']

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)[:220]
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class Clinic(TimestampedModel):
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name='clinics'
    )
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, blank=True)
    timezone = models.CharField(max_length=64, default='America/New_York')
    is_active = models.BooleanField(default=True)

    # --- Background sync configuration (drives run_scheduler) -----------------
    sync_enabled = models.BooleanField(
        default=True,
        help_text="If false, run_scheduler will skip this clinic entirely.",
    )
    sync_schedule_cron = models.CharField(
        max_length=64,
        default='0 2 * * *',
        help_text=(
            "Standard 5-field cron expression evaluated by croniter. "
            "Default '0 2 * * *' = nightly at 02:00 in the clinic's configured timezone."
        ),
    )
    last_synced_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'clinics_clinic'
        ordering = ['name']
        unique_together = [('organization', 'slug')]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)[:220]
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.organization.name} / {self.name}"


class ClinicUser(TimestampedModel):
    ROLE_OWNER = 'owner'
    ROLE_ADMIN = 'admin'
    ROLE_STAFF = 'staff'
    ROLE_CHOICES = [
        (ROLE_OWNER, 'Owner'),
        (ROLE_ADMIN, 'Admin'),
        (ROLE_STAFF, 'Staff'),
    ]

    clinic = models.ForeignKey(
        Clinic, on_delete=models.CASCADE, related_name='memberships'
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='clinic_memberships'
    )
    role = models.CharField(max_length=16, choices=ROLE_CHOICES, default=ROLE_STAFF)

    class Meta:
        db_table = 'clinics_clinic_user'
        unique_together = [('clinic', 'user')]
        ordering = ['clinic_id', 'role']

    def __str__(self) -> str:
        return f"{self.user.email} @ {self.clinic.name} ({self.role})"
