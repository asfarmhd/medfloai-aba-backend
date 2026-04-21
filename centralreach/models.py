"""
CentralReach integration models.

Design:
  - Every client-scoped row has `clinic` FK (multi-tenant isolation).
  - `raw` / `raw_basics` JSON fields preserve the full extractor output so we
    can re-normalize without re-scraping if the normalizer evolves.
  - `CentralReachCredential` stores per-clinic service-account creds with the
    password Fernet-encrypted.
  - `CentralReachSession` stores only the *location* of the storage_state
    blob (the actual blob lives in the configured storage adapter), plus
    expiry metadata. No raw cookies in the DB.
  - `SyncJob` tracks each scraper run — status + counters + any per-entity
    errors — so the UI can show progress/history.
"""
from __future__ import annotations

from django.conf import settings
from django.db import models

from clinics.models import Clinic, TimestampedModel


# =============================================================================
# CREDENTIALS + SESSION
# =============================================================================

class CentralReachCredential(TimestampedModel):
    """Per-clinic CR service-account. Password is Fernet-encrypted at rest."""

    clinic = models.OneToOneField(
        Clinic, on_delete=models.CASCADE, related_name='cr_credential'
    )
    email = models.EmailField(help_text="CR login email.")
    password_encrypted = models.TextField(help_text="Fernet ciphertext of the CR password.")
    app_id = models.CharField(
        max_length=64,
        default='blossomabaadmin',
        help_text="Tenant slug used by CR's application/tenant picker.",
    )

    class Meta:
        db_table = 'cr_credential'

    def __str__(self) -> str:
        return f"CR creds for {self.clinic.name}"


class CentralReachSession(TimestampedModel):
    """Pointer to a captured Playwright storage_state blob. The blob itself
    lives in the configured SessionStorageAdapter.
    """

    clinic = models.OneToOneField(
        Clinic, on_delete=models.CASCADE, related_name='cr_session'
    )
    storage_key = models.CharField(
        max_length=255,
        help_text="Adapter-specific key (e.g., 'cr_sessions/{clinic_id}/storage_state.json').",
    )
    captured_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    cookies_count = models.IntegerField(default=0)
    is_valid = models.BooleanField(default=True)

    class Meta:
        db_table = 'cr_session'

    def __str__(self) -> str:
        return f"CR session for {self.clinic.name} (valid={self.is_valid})"


# =============================================================================
# CLIENT + DIRECT RELATIONS
# =============================================================================

class CentralReachClient(TimestampedModel):
    """A patient/client record mirrored from CR."""

    clinic = models.ForeignKey(
        Clinic, on_delete=models.CASCADE, related_name='cr_clients'
    )
    cr_client_id = models.BigIntegerField(help_text="CR's internal contact id.")

    # Core demographics (normalized from /crxapi/contacts/{id}/basics).
    first_name = models.CharField(max_length=120, blank=True)
    last_name = models.CharField(max_length=120, blank=True)
    dob = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=32, blank=True)

    # Guardian (common for ABA — clients are children).
    guardian_first_name = models.CharField(max_length=120, blank=True)
    guardian_last_name = models.CharField(max_length=120, blank=True)
    guardian_phone = models.CharField(max_length=40, blank=True)
    guardian_email = models.EmailField(blank=True)

    # Status flags + raw payload for fields we haven't normalized yet.
    status = models.CharField(max_length=32, blank=True, help_text="e.g. active / on_hold / discharged")
    is_active = models.BooleanField(default=True)

    raw_basics = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'cr_client'
        unique_together = [('clinic', 'cr_client_id')]
        indexes = [
            models.Index(fields=['clinic', 'last_name', 'first_name']),
        ]
        ordering = ['last_name', 'first_name']

    def __str__(self) -> str:
        return f"{self.last_name}, {self.first_name} (cr_id={self.cr_client_id})"


class CRInsurance(TimestampedModel):
    client = models.ForeignKey(
        CentralReachClient, on_delete=models.CASCADE, related_name='insurances'
    )
    cr_insurance_id = models.BigIntegerField()
    payer_name = models.CharField(max_length=200, blank=True)
    policy_number = models.CharField(max_length=100, blank=True)
    group_number = models.CharField(max_length=100, blank=True)
    plan_type = models.CharField(max_length=100, blank=True)
    is_primary = models.BooleanField(default=False)
    auth_exists = models.BooleanField(
        default=False,
        help_text='CR flags hasAuthorization="*" on this insurance.',
    )
    effective_date = models.DateField(null=True, blank=True)
    term_date = models.DateField(null=True, blank=True)
    verification_status = models.CharField(max_length=60, blank=True)

    raw = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'cr_insurance'
        unique_together = [('client', 'cr_insurance_id')]

    def __str__(self) -> str:
        return f"{self.payer_name or 'Insurance'} for {self.client}"


class CRAuthorizationSummary(TimestampedModel):
    """One row per (client, payor) summarizing all auths under that payor.

    Data source: /api/?billingmanager.loadauthorizationspayor (PascalCase).
    Fields match the per-payor keys we observed during discovery
    (authUnits, authUnitsRem, authHours, authWeeks, authAmount, etc.).
    """

    client = models.ForeignKey(
        CentralReachClient, on_delete=models.CASCADE, related_name='auth_summaries'
    )
    cr_payor_id = models.BigIntegerField(null=True, blank=True)
    payor_name = models.CharField(max_length=200)
    auth_number = models.CharField(max_length=120, blank=True)

    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True, db_index=True)

    # Units/hours/amount — authorized, used, remaining.
    units_authorized = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    units_used = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    units_remaining = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    hours_authorized = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    hours_remaining = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    amount_authorized = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    amount_remaining = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)

    # Window metadata CR exposes directly.
    weeks = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    months = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    raw = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'cr_authorization_summary'
        indexes = [
            models.Index(fields=['end_date']),
            models.Index(fields=['client', 'payor_name']),
        ]

    def __str__(self) -> str:
        return f"{self.payor_name} auth for {self.client}"


class CRCareTeamMember(TimestampedModel):
    client = models.ForeignKey(
        CentralReachClient, on_delete=models.CASCADE, related_name='care_team'
    )
    cr_user_id = models.BigIntegerField(null=True, blank=True)
    name = models.CharField(max_length=200)
    role = models.CharField(max_length=80, blank=True, help_text="BCBA / RBT / BCaBA / etc.")
    email = models.EmailField(blank=True)

    raw = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'cr_care_team_member'


class CRMetadata(TimestampedModel):
    """Clinic-defined custom fields attached to the client.

    CR lets each clinic define extra fields (allergies, behaviors of concern,
    PCP, etc.). We store the whole set as a JSON blob plus an index of
    field names for search.
    """

    client = models.OneToOneField(
        CentralReachClient, on_delete=models.CASCADE, related_name='metadata'
    )
    custom_fields = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'cr_metadata'


class CRAppointment(TimestampedModel):
    client = models.ForeignKey(
        CentralReachClient, on_delete=models.CASCADE, related_name='appointments'
    )
    cr_appointment_id = models.BigIntegerField()
    start_at = models.DateTimeField(null=True, blank=True)
    end_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=40, blank=True)
    service_code = models.CharField(max_length=40, blank=True)
    provider_name = models.CharField(max_length=200, blank=True)

    raw = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'cr_appointment'
        unique_together = [('client', 'cr_appointment_id')]
        indexes = [models.Index(fields=['start_at'])]


class CRBillingEntry(TimestampedModel):
    client = models.ForeignKey(
        CentralReachClient, on_delete=models.CASCADE, related_name='billing_entries'
    )
    cr_entry_id = models.BigIntegerField()
    service_date = models.DateField(null=True, blank=True)
    service_code = models.CharField(max_length=40, blank=True)
    units = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    claim_status = models.CharField(max_length=40, blank=True)

    raw = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'cr_billing_entry'
        unique_together = [('client', 'cr_entry_id')]
        indexes = [models.Index(fields=['service_date'])]


# =============================================================================
# SYNC JOB TRACKING
# =============================================================================

class SyncJob(TimestampedModel):
    STATUS_PENDING = 'pending'
    STATUS_RUNNING = 'running'
    STATUS_SUCCEEDED = 'succeeded'
    STATUS_PARTIAL = 'partial'
    STATUS_FAILED = 'failed'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_RUNNING, 'Running'),
        (STATUS_SUCCEEDED, 'Succeeded'),
        (STATUS_PARTIAL, 'Partial'),
        (STATUS_FAILED, 'Failed'),
    ]

    TRIGGER_MANUAL = 'manual'
    TRIGGER_API = 'api'
    TRIGGER_SCHEDULE = 'schedule'
    TRIGGER_CHOICES = [
        (TRIGGER_MANUAL, 'Manual (CLI)'),
        (TRIGGER_API, 'API (on-demand refresh)'),
        (TRIGGER_SCHEDULE, 'Scheduled (run_scheduler)'),
    ]

    # How much of the clinic's data this job covers.
    SCOPE_FULL = 'full'                   # All clients + all stages (nightly / ad-hoc full rebuild)
    SCOPE_CLIENTS_LIST = 'clients_list'   # Just the client roster — no per-client fan-out
    SCOPE_SINGLE_CLIENT = 'single_client' # All stages for a single client (per target_cr_client_id)
    SCOPE_CHOICES = [
        (SCOPE_FULL, 'Full (all clients, all stages)'),
        (SCOPE_CLIENTS_LIST, 'Client list only'),
        (SCOPE_SINGLE_CLIENT, 'Single client'),
    ]

    clinic = models.ForeignKey(Clinic, on_delete=models.CASCADE, related_name='sync_jobs')
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_PENDING)
    trigger = models.CharField(max_length=16, choices=TRIGGER_CHOICES, default=TRIGGER_MANUAL)
    scope = models.CharField(max_length=24, choices=SCOPE_CHOICES, default=SCOPE_FULL)

    # Populated when scope == 'single_client'. Stored as the CR-side id so the
    # job is readable even after the local row is deleted.
    target_cr_client_id = models.BigIntegerField(null=True, blank=True)

    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='triggered_sync_jobs',
    )

    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    # Counters: {'clients': 75, 'insurances': 80, 'auth_summaries': 20, ...}
    counts = models.JSONField(default=dict, blank=True)
    # List of {'client_id': 123, 'stage': 'insurances', 'error': '...'} dicts.
    errors = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = 'cr_sync_job'
        ordering = ['-created_at']
        indexes = [models.Index(fields=['clinic', '-created_at'])]

    def __str__(self) -> str:
        return f"SyncJob #{self.pk} {self.clinic.name} [{self.scope}/{self.status}]"
