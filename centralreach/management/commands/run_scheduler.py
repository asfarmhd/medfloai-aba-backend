"""
python manage.py run_scheduler

Long-running loop that wakes up every SCHEDULER_TICK_SECONDS, walks each
sync-enabled Clinic, and fires SyncOrchestrator in a daemon thread when the
clinic's `sync_schedule_cron` indicates it's due.

Designed to be safe to kill (Ctrl-C) and restart — state is derived entirely
from Clinic.last_synced_at, so there's nothing to corrupt on a crash.

Mirrors the long-running coordinator pattern from
g:/medfloai-Backend/scrapers/services/vm_daemon/coordinator.py without
pulling in any of that file's Epic-specific wiring.

Production deployment:
    Option A — run this as a sidecar container alongside the web service.
    Option B — don't run it; use GCP Cloud Scheduler to fire
               POST /api/clinics/<id>/sync/ on the same schedule.
"""
from __future__ import annotations

import logging
import signal
import threading
import time
from datetime import datetime, timezone as dt_timezone

from croniter import croniter
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from clinics.models import Clinic
from centralreach.models import SyncJob
from centralreach.services.sync_orchestrator import SyncOrchestrator


logger = logging.getLogger('security')  # reuse the JSON-formatted handler for audit trail


class Command(BaseCommand):
    help = "Long-running loop that fires SyncOrchestrator for due clinics."

    def add_arguments(self, parser):
        parser.add_argument(
            '--once', action='store_true',
            help='Run one pass then exit (useful for cron-triggered Cloud Run jobs).',
        )

    def handle(self, *args, **opts):
        stop_event = threading.Event()

        def _handle_sigint(signum, frame):
            self.stdout.write(self.style.WARNING('\n[scheduler] shutdown signal received; draining in-flight syncs...'))
            stop_event.set()

        signal.signal(signal.SIGINT, _handle_sigint)
        try:
            signal.signal(signal.SIGTERM, _handle_sigint)
        except (AttributeError, ValueError):
            # SIGTERM is unavailable on Windows — fine, SIGINT covers Ctrl-C.
            pass

        tick_seconds = settings.SCHEDULER_TICK_SECONDS
        self.stdout.write(self.style.NOTICE(
            f'[scheduler] starting (tick every {tick_seconds}s). Ctrl-C to stop.'
        ))

        # Track currently-running clinic syncs so we don't double-fire.
        in_flight: dict[int, threading.Thread] = {}

        while not stop_event.is_set():
            try:
                self._tick(in_flight)
            except Exception:
                logger.exception('[scheduler] unexpected error in tick loop')

            if opts.get('once'):
                break
            stop_event.wait(timeout=tick_seconds)

        # Drain
        for thr in list(in_flight.values()):
            thr.join(timeout=600)
        self.stdout.write(self.style.NOTICE('[scheduler] stopped cleanly.'))

    # -------------------------------------------------------------------------
    def _tick(self, in_flight: dict[int, threading.Thread]) -> None:
        now = timezone.now()

        # Clean up finished threads first.
        for cid, thr in list(in_flight.items()):
            if not thr.is_alive():
                in_flight.pop(cid, None)

        clinics = Clinic.objects.filter(is_active=True, sync_enabled=True)
        for clinic in clinics:
            if clinic.pk in in_flight:
                continue  # already syncing

            if not self._is_due(clinic, now):
                continue

            self.stdout.write(f'[scheduler] due: clinic={clinic.pk} {clinic.name}')
            thr = threading.Thread(
                target=self._run_sync,
                args=(clinic.pk,),
                name=f'sync-clinic-{clinic.pk}',
                daemon=True,
            )
            thr.start()
            in_flight[clinic.pk] = thr

    def _is_due(self, clinic: Clinic, now: datetime) -> bool:
        """True if the clinic's cron schedule fires at-or-before `now`
        since its last completed sync (or since epoch if never synced)."""
        try:
            baseline = clinic.last_synced_at or datetime(1970, 1, 1, tzinfo=dt_timezone.utc)
            itr = croniter(clinic.sync_schedule_cron, baseline)
            next_run = itr.get_next(datetime)
            return next_run <= now
        except Exception as exc:
            logger.warning('[scheduler] bad cron for clinic %s: %s', clinic.pk, exc)
            return False

    def _run_sync(self, clinic_id: int) -> None:
        """Thread entry point — one SyncOrchestrator run."""
        try:
            clinic = Clinic.objects.get(pk=clinic_id)
        except Clinic.DoesNotExist:
            return
        try:
            SyncOrchestrator(clinic).run(trigger=SyncJob.TRIGGER_SCHEDULE)
        except Exception:
            logger.exception('[scheduler] clinic=%s sync failed', clinic_id)
