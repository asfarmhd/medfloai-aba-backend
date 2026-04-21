"""
python manage.py refresh_cr_session <clinic_id> [--headless]

Drives Playwright through the CR login flow for the given clinic's service
account, persists the resulting storage_state via SessionManager, and marks
the DB row valid + unexpired.

Default mode is headful so the operator can watch the flow (or step through
MFA if CR ever adds it). Pass --headless for unattended refresh on servers.
"""
from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from centralreach.models import CentralReachCredential
from centralreach.scraper.login import CentralReachLoginError, LoginCredentials, run_login
from centralreach.services.credential_vault import decrypt_password
from centralreach.services.session_manager import SessionManager
from clinics.models import Clinic


class Command(BaseCommand):
    help = "Run a fresh CentralReach login via Playwright for the given clinic and save the session."

    def add_arguments(self, parser):
        parser.add_argument('clinic_id', type=int, help='The Clinic.pk to refresh the session for.')
        parser.add_argument(
            '--headless', action='store_true',
            help='Run Chromium headless (default: visible browser so you can watch).',
        )

    def handle(self, *args, **opts):
        clinic_id: int = opts['clinic_id']
        headless: bool = opts['headless']

        try:
            clinic = Clinic.objects.get(pk=clinic_id, is_active=True)
        except Clinic.DoesNotExist:
            raise CommandError(f'No active Clinic with id={clinic_id}')

        try:
            cred = clinic.cr_credential
        except CentralReachCredential.DoesNotExist:
            raise CommandError(
                f'Clinic {clinic_id} has no CentralReachCredential. '
                f'Run `seed_dev_data` (or create one in the admin UI) first.'
            )

        self.stdout.write(f'Refreshing CR session for clinic {clinic.name} (id={clinic_id})...')

        credentials = LoginCredentials(
            email=cred.email,
            password=decrypt_password(cred.password_encrypted),
            app_id=cred.app_id,
        )

        try:
            storage_state = run_login(credentials, headless=headless)
        except CentralReachLoginError as exc:
            raise CommandError(f'Login failed: {exc}') from exc

        manager = SessionManager()
        session = manager.save_storage_state(clinic, storage_state)

        cookie_count = len(storage_state.get('cookies') or [])
        self.stdout.write(self.style.SUCCESS(
            f'Saved CR session: {cookie_count} cookies, expires_at={session.expires_at:%Y-%m-%d %H:%M %Z}'
        ))
