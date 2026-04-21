"""
SyncOrchestrator — the CR scraper pipeline, three granularities.

Usage:
    orchestrator = SyncOrchestrator(clinic)

    orchestrator.run(trigger=...)                # full: list + fan-out per client
    orchestrator.sync_clients_list(trigger=...)  # just the roster
    orchestrator.sync_client(cr_client_id=123, trigger=...)  # one client, all stages

Each method returns a persisted `SyncJob` row with status + counts + errors,
and (on success) updates `Clinic.last_synced_at` so the UI freshness indicator
reflects any successful touch.
"""
from __future__ import annotations

import logging
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Callable

from django.db import transaction
from django.utils import timezone

from clinics.models import Clinic
from centralreach.models import (
    CentralReachClient,
    CRAppointment,
    CRAuthorizationSummary,
    CRBillingEntry,
    CRCareTeamMember,
    CRInsurance,
    CRMetadata,
    SyncJob,
)
from centralreach.scraper.clients import (
    CentralReachApiError,
    CrxApiClient,
    LegacyApiClient,
    SessionExpiredError,
)
from centralreach.scraper.login import (
    CentralReachLoginError,
    LoginCredentials,
    run_login,
)
from centralreach.scraper.normalizers import (
    normalize_appointment_rows,
    normalize_authorization_summary_rows,
    normalize_billing_entry_rows,
    normalize_care_team_rows,
    normalize_client_basics,
    normalize_client_list_row,
    normalize_insurance_rows,
    normalize_metadata,
)
from centralreach.services.credential_vault import decrypt_password
from centralreach.services.session_manager import SessionExpired, SessionManager


logger = logging.getLogger(__name__)


@dataclass
class SyncOptions:
    limit: int | None = None
    skip_appointments: bool = False
    skip_billing: bool = False
    history_days: int = 90
    future_days: int = 365
    max_login_attempts: int = 1
    max_workers: int = 4


@dataclass
class Counters:
    clients: int = 0
    client_basics: int = 0
    insurances: int = 0
    auth_summaries: int = 0
    care_team: int = 0
    metadata: int = 0
    appointments: int = 0
    billing_entries: int = 0
    errors: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            'clients': self.clients,
            'client_basics': self.client_basics,
            'insurances': self.insurances,
            'auth_summaries': self.auth_summaries,
            'care_team': self.care_team,
            'metadata': self.metadata,
            'appointments': self.appointments,
            'billing_entries': self.billing_entries,
        }


class SyncOrchestrator:
    def __init__(self, clinic: Clinic, *, options: SyncOptions | None = None):
        self.clinic = clinic
        self.options = options or SyncOptions()
        self.session_manager = SessionManager()
        self._crxapi: CrxApiClient | None = None
        self._legacy: LegacyApiClient | None = None

    # =========================================================================
    # Public entry points — one per granularity
    # =========================================================================

    def run(self, *, trigger: str = SyncJob.TRIGGER_MANUAL, triggered_by=None) -> SyncJob:
        """Full sync — client roster + all per-client stages."""
        job = self._start_job(
            scope=SyncJob.SCOPE_FULL,
            trigger=trigger,
            triggered_by=triggered_by,
        )
        counters = Counters()
        try:
            self._ensure_api_clients()
            cr_ids = self._list_clients(counters)
            self._fanout_per_client(cr_ids, counters)
            job.status = SyncJob.STATUS_PARTIAL if counters.errors else SyncJob.STATUS_SUCCEEDED
        except (CentralReachLoginError, SessionExpiredError, SessionExpired) as exc:
            counters.errors.append({'stage': 'session', 'error': str(exc)})
            job.status = SyncJob.STATUS_FAILED
            logger.warning('SyncJob %s session failure: %s', job.pk, exc)
        except Exception as exc:
            counters.errors.append({
                'stage': 'orchestrator', 'error': str(exc),
                'traceback': traceback.format_exc(),
            })
            job.status = SyncJob.STATUS_FAILED
            logger.exception('SyncJob %s unexpected failure', job.pk)
        finally:
            self._finalize_job(job, counters)
        return job

    def sync_clients_list(
        self, *, trigger: str = SyncJob.TRIGGER_API, triggered_by=None
    ) -> SyncJob:
        """Refresh just the client roster — the fast path for a "client list"
        page's Refresh button. No per-client fan-out.
        """
        job = self._start_job(
            scope=SyncJob.SCOPE_CLIENTS_LIST,
            trigger=trigger,
            triggered_by=triggered_by,
        )
        counters = Counters()
        try:
            self._ensure_api_clients()
            self._list_clients(counters)
            job.status = SyncJob.STATUS_SUCCEEDED
        except (CentralReachLoginError, SessionExpiredError, SessionExpired) as exc:
            counters.errors.append({'stage': 'session', 'error': str(exc)})
            job.status = SyncJob.STATUS_FAILED
        except Exception as exc:
            counters.errors.append({
                'stage': 'clients_list', 'error': str(exc),
                'traceback': traceback.format_exc(),
            })
            job.status = SyncJob.STATUS_FAILED
            logger.exception('SyncJob %s (clients_list) failure', job.pk)
        finally:
            self._finalize_job(job, counters)
        return job

    def sync_client(
        self,
        cr_client_id: int,
        *,
        trigger: str = SyncJob.TRIGGER_API,
        triggered_by=None,
    ) -> SyncJob:
        """Refresh a single client's full detail — drives the client-detail
        page's Refresh button. All 7 per-client stages, one client."""
        job = self._start_job(
            scope=SyncJob.SCOPE_SINGLE_CLIENT,
            trigger=trigger,
            triggered_by=triggered_by,
            target_cr_client_id=cr_client_id,
        )
        counters = Counters()
        try:
            self._ensure_api_clients()
            # Ensure the client row exists locally — if this is the first time
            # we've seen this cr_client_id (e.g., it appeared in CR after our
            # last list sync), create a minimal row from a basics call so the
            # FK from related rows is valid.
            self._ensure_client_row_exists(cr_client_id, counters)
            self._sync_one_client(cr_client_id, counters)
            job.status = SyncJob.STATUS_PARTIAL if counters.errors else SyncJob.STATUS_SUCCEEDED
        except (CentralReachLoginError, SessionExpiredError, SessionExpired) as exc:
            counters.errors.append({'stage': 'session', 'error': str(exc)})
            job.status = SyncJob.STATUS_FAILED
        except Exception as exc:
            counters.errors.append({
                'stage': 'single_client', 'cr_client_id': cr_client_id,
                'error': str(exc), 'traceback': traceback.format_exc(),
            })
            job.status = SyncJob.STATUS_FAILED
            logger.exception('SyncJob %s (single_client %s) failure', job.pk, cr_client_id)
        finally:
            self._finalize_job(job, counters)
        return job

    # =========================================================================
    # Shared infrastructure
    # =========================================================================

    def _start_job(
        self,
        *,
        scope: str,
        trigger: str,
        triggered_by=None,
        target_cr_client_id: int | None = None,
    ) -> SyncJob:
        return SyncJob.objects.create(
            clinic=self.clinic,
            scope=scope,
            status=SyncJob.STATUS_RUNNING,
            trigger=trigger,
            triggered_by=triggered_by,
            target_cr_client_id=target_cr_client_id,
            started_at=timezone.now(),
        )

    def _finalize_job(self, job: SyncJob, counters: Counters) -> None:
        job.finished_at = timezone.now()
        job.counts = counters.to_dict()
        job.errors = counters.errors
        job.save()
        if job.status in (SyncJob.STATUS_SUCCEEDED, SyncJob.STATUS_PARTIAL):
            Clinic.objects.filter(pk=self.clinic.pk).update(last_synced_at=job.finished_at)

    def _ensure_api_clients(self) -> None:
        """Acquire a valid CR session (Playwright re-login if needed) and build
        the two HTTP clients. Memoized — safe to call repeatedly."""
        if self._crxapi and self._legacy:
            return
        storage_state = self._acquire_session()
        self._crxapi = CrxApiClient(storage_state)
        self._legacy = LegacyApiClient(storage_state)

    def _acquire_session(self) -> dict:
        attempts = 0
        while True:
            try:
                return self.session_manager.get_valid_storage_state(self.clinic)
            except SessionExpired:
                if attempts >= self.options.max_login_attempts:
                    raise
                attempts += 1
                logger.info(
                    'Clinic %s has no valid CR session — running Playwright login (attempt %d)',
                    self.clinic.pk, attempts,
                )
                cred = self.clinic.cr_credential  # type: ignore[attr-defined]
                credentials = LoginCredentials(
                    email=cred.email,
                    password=decrypt_password(cred.password_encrypted),
                    app_id=cred.app_id,
                )
                storage_state = run_login(credentials, headless=True)
                self.session_manager.save_storage_state(self.clinic, storage_state)

    # =========================================================================
    # Stage: client roster
    # =========================================================================

    def _list_clients(self, counters: Counters) -> list[int]:
        """Pull the CR client roster, upsert CentralReachClient rows, return
        the list of cr_client_ids that were seen (respecting options.limit).
        """
        assert self._crxapi is not None
        page = 1
        cr_ids: list[int] = []
        while True:
            raw = self._crxapi.list_clients(page=page, page_size=200)
            items = raw.get('items') or []
            if not items:
                break

            with transaction.atomic():
                for row in items:
                    if self.options.limit and counters.clients >= self.options.limit:
                        break
                    kwargs = normalize_client_list_row(row)
                    cr_client_id = kwargs.pop('cr_client_id', None)
                    if cr_client_id is None:
                        continue
                    CentralReachClient.objects.update_or_create(
                        clinic=self.clinic,
                        cr_client_id=cr_client_id,
                        defaults=kwargs,
                    )
                    cr_ids.append(cr_client_id)
                    counters.clients += 1

            if not raw.get('next') or (self.options.limit and counters.clients >= self.options.limit):
                break
            page += 1
        return cr_ids

    # =========================================================================
    # Stage: per-client fan-out
    # =========================================================================

    def _fanout_per_client(self, cr_ids: list[int], counters: Counters) -> None:
        with ThreadPoolExecutor(max_workers=self.options.max_workers) as pool:
            futures = {
                pool.submit(self._sync_one_client, cid, counters): cid
                for cid in cr_ids
            }
            for fut in as_completed(futures):
                cid = futures[fut]
                try:
                    fut.result()
                except SessionExpiredError as exc:
                    counters.errors.append({
                        'stage': 'client_fanout', 'cr_client_id': cid, 'error': str(exc),
                    })
                    self.session_manager.mark_invalid(self.clinic)
                    raise
                except Exception as exc:
                    counters.errors.append({
                        'stage': 'client_fanout', 'cr_client_id': cid, 'error': str(exc),
                    })
                    logger.warning('Fan-out error for client %s: %s', cid, exc)

    def _ensure_client_row_exists(self, cr_client_id: int, counters: Counters) -> None:
        """Create the CentralReachClient row if we've never seen this id.

        Only called from sync_client() — the full sync's _list_clients()
        already handles the create-on-first-sight path.
        """
        assert self._crxapi is not None
        if CentralReachClient.objects.filter(
            clinic=self.clinic, cr_client_id=cr_client_id
        ).exists():
            return
        # Unknown id — fetch basics and create the row.
        raw = self._crxapi.client_basics(cr_client_id)
        kwargs = normalize_client_basics(raw)
        CentralReachClient.objects.create(
            clinic=self.clinic,
            cr_client_id=cr_client_id,
            **kwargs,
        )
        counters.clients += 1
        counters.client_basics += 1

    def _sync_one_client(self, cr_client_id: int, counters: Counters) -> None:
        """Run all per-client stages for one cr_client_id."""
        assert self._crxapi is not None
        assert self._legacy is not None
        try:
            client = CentralReachClient.objects.get(
                clinic=self.clinic, cr_client_id=cr_client_id
            )
        except CentralReachClient.DoesNotExist:
            return  # caller should have ensured the row; skip silently

        self._safe_stage(counters, 'basics', cr_client_id,
                         lambda: self._basics(client, counters))
        self._safe_stage(counters, 'insurances', cr_client_id,
                         lambda: self._insurances(client, counters))
        self._safe_stage(counters, 'metadata', cr_client_id,
                         lambda: self._metadata(client, counters))
        self._safe_stage(counters, 'care_team', cr_client_id,
                         lambda: self._care_team(client, counters))
        self._safe_stage(counters, 'auth_summary', cr_client_id,
                         lambda: self._auth_summary(client, counters))
        if not self.options.skip_appointments:
            self._safe_stage(counters, 'appointments', cr_client_id,
                             lambda: self._appointments(client, counters))
        if not self.options.skip_billing:
            self._safe_stage(counters, 'billing', cr_client_id,
                             lambda: self._billing(client, counters))

    def _safe_stage(
        self, counters: Counters, stage: str, cr_client_id: int, fn: Callable[[], None],
    ) -> None:
        try:
            fn()
        except SessionExpiredError:
            raise
        except CentralReachApiError as exc:
            counters.errors.append({'stage': stage, 'cr_client_id': cr_client_id, 'error': str(exc)})
        except Exception as exc:
            counters.errors.append({
                'stage': stage, 'cr_client_id': cr_client_id,
                'error': f'{type(exc).__name__}: {exc}',
            })

    # =========================================================================
    # Stage: per-entity upserts (unchanged — just no longer take api args)
    # =========================================================================

    def _basics(self, client: CentralReachClient, counters: Counters) -> None:
        assert self._crxapi is not None
        raw = self._crxapi.client_basics(client.cr_client_id)
        kwargs = normalize_client_basics(raw)
        for k, v in kwargs.items():
            setattr(client, k, v)
        client.save(update_fields=list(kwargs.keys()) + ['updated_at'])
        counters.client_basics += 1

    def _insurances(self, client: CentralReachClient, counters: Counters) -> None:
        assert self._crxapi is not None
        raw = self._crxapi.client_insurances(client.cr_client_id)
        rows = normalize_insurance_rows(raw)
        with transaction.atomic():
            seen_ids = []
            for r in rows:
                iid = r.pop('cr_insurance_id', None)
                if iid is None:
                    continue
                CRInsurance.objects.update_or_create(
                    client=client, cr_insurance_id=iid, defaults=r,
                )
                seen_ids.append(iid)
            CRInsurance.objects.filter(client=client).exclude(cr_insurance_id__in=seen_ids).delete()
        counters.insurances += len(rows)

    def _metadata(self, client: CentralReachClient, counters: Counters) -> None:
        assert self._crxapi is not None
        raw = self._crxapi.client_metadata(client.cr_client_id)
        kwargs = normalize_metadata(raw)
        CRMetadata.objects.update_or_create(client=client, defaults=kwargs)
        counters.metadata += 1

    def _care_team(self, client: CentralReachClient, counters: Counters) -> None:
        assert self._crxapi is not None
        raw = self._crxapi.client_care_team(client.cr_client_id)
        rows = normalize_care_team_rows(raw)
        with transaction.atomic():
            CRCareTeamMember.objects.filter(client=client).delete()
            CRCareTeamMember.objects.bulk_create([
                CRCareTeamMember(client=client, **r) for r in rows
            ])
        counters.care_team += len(rows)

    def _auth_summary(self, client: CentralReachClient, counters: Counters) -> None:
        assert self._legacy is not None
        raw = self._legacy.load_authorizations_by_payor(client.cr_client_id)
        rows = normalize_authorization_summary_rows(raw)
        with transaction.atomic():
            CRAuthorizationSummary.objects.filter(client=client).delete()
            CRAuthorizationSummary.objects.bulk_create([
                CRAuthorizationSummary(client=client, **r) for r in rows
            ])
        counters.auth_summaries += len(rows)

    def _appointments(self, client: CentralReachClient, counters: Counters) -> None:
        assert self._legacy is not None
        today = date.today()
        start = today - timedelta(days=self.options.history_days)
        end = today + timedelta(days=self.options.future_days)
        raw = self._legacy.load_contact_appointments(
            client.cr_client_id,
            start_date=start.strftime('%m/%d/%Y'),
            end_date=end.strftime('%m/%d/%Y'),
            page_size=200,
        )
        rows = normalize_appointment_rows(raw)
        with transaction.atomic():
            for r in rows:
                aid = r.pop('cr_appointment_id', None)
                if aid is None:
                    continue
                CRAppointment.objects.update_or_create(
                    client=client, cr_appointment_id=aid, defaults=r,
                )
        counters.appointments += len(rows)

    def _billing(self, client: CentralReachClient, counters: Counters) -> None:
        assert self._legacy is not None
        today = date.today()
        start = today - timedelta(days=self.options.history_days)
        end = today
        raw = self._legacy.load_contact_billing_entries(
            client.cr_client_id,
            start_date=start.strftime('%m/%d/%Y'),
            end_date=end.strftime('%m/%d/%Y'),
            page_size=200,
        )
        rows = normalize_billing_entry_rows(raw)
        with transaction.atomic():
            for r in rows:
                eid = r.pop('cr_entry_id', None)
                if eid is None:
                    continue
                CRBillingEntry.objects.update_or_create(
                    client=client, cr_entry_id=eid, defaults=r,
                )
        counters.billing_entries += len(rows)
