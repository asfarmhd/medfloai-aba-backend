"""
python manage.py sync_centralreach <clinic_id> [--limit N] [--skip-appointments] [--skip-billing]

Runs the full SyncOrchestrator pipeline against the given clinic. Useful for:
  - Local ad-hoc refreshes during development.
  - A one-off Cloud Run job (e.g., `gcloud run jobs execute aba-cr-sync`).
  - CI/integration tests.

The on-demand POST /sync/ endpoint and the run_scheduler daemon both route
through `SyncOrchestrator.run()` — this command is just the CLI mouth.
"""
from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from clinics.models import Clinic

from centralreach.models import SyncJob
from centralreach.services.sync_orchestrator import SyncOptions, SyncOrchestrator


class Command(BaseCommand):
    help = "Run a full CentralReach sync for the given clinic."

    def add_arguments(self, parser):
        parser.add_argument('clinic_id', type=int)
        parser.add_argument('--limit', type=int, default=None,
                            help='Cap the number of clients fanned out (useful for smoke tests).')
        parser.add_argument('--skip-appointments', action='store_true')
        parser.add_argument('--skip-billing', action='store_true')
        parser.add_argument('--history-days', type=int, default=90)
        parser.add_argument('--future-days', type=int, default=365)

    def handle(self, *args, **opts):
        try:
            clinic = Clinic.objects.get(pk=opts['clinic_id'], is_active=True)
        except Clinic.DoesNotExist:
            raise CommandError(f'No active Clinic with id={opts["clinic_id"]}')

        options = SyncOptions(
            limit=opts.get('limit'),
            skip_appointments=opts.get('skip_appointments', False),
            skip_billing=opts.get('skip_billing', False),
            history_days=opts['history_days'],
            future_days=opts['future_days'],
        )

        self.stdout.write(f'Starting sync for clinic {clinic.name} (id={clinic.pk})...')
        job = SyncOrchestrator(clinic, options=options).run(trigger=SyncJob.TRIGGER_MANUAL)

        self._print_summary(job)

    def _print_summary(self, job: SyncJob) -> None:
        style = self.style.SUCCESS if job.status == SyncJob.STATUS_SUCCEEDED else (
            self.style.WARNING if job.status == SyncJob.STATUS_PARTIAL else self.style.ERROR
        )
        self.stdout.write(style(f'SyncJob #{job.pk} -> {job.status}'))
        for k, v in (job.counts or {}).items():
            self.stdout.write(f'  {k:<18} {v}')
        if job.errors:
            self.stdout.write(self.style.WARNING(f'  errors:  {len(job.errors)}'))
            for err in job.errors[:5]:
                self.stdout.write(f'    {err}')
            if len(job.errors) > 5:
                self.stdout.write(f'    ... and {len(job.errors) - 5} more')
