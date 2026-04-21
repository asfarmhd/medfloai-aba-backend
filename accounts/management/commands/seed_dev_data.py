"""
Idempotent seed for local development.

Creates:
  - Organization "Blossom ABA"
  - Clinic "Blossom Clinic" under that org
  - Admin User (email from SEED_ADMIN_EMAIL env, uid backfilled on first login)
  - ClinicUser membership (role=owner)
  - CentralReachCredential for the clinic (from CR_USERNAME/CR_PASSWORD env,
    password encrypted with CR_ENCRYPTION_KEY)

Safe to run repeatedly — uses get_or_create / update_or_create throughout.
"""
from __future__ import annotations

import os

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import User
from clinics.models import Clinic, ClinicUser, Organization


class Command(BaseCommand):
    help = "Idempotently seed a dev Organization + Clinic + admin user + CR credentials."

    def add_arguments(self, parser):
        parser.add_argument(
            '--organization', default='Blossom ABA',
            help="Organization name (default: 'Blossom ABA').",
        )
        parser.add_argument(
            '--clinic', default='Blossom Clinic',
            help="Clinic name (default: 'Blossom Clinic').",
        )

    @transaction.atomic
    def handle(self, *args, **opts):
        org_name: str = opts['organization']
        clinic_name: str = opts['clinic']

        admin_email = os.environ.get('SEED_ADMIN_EMAIL', 'admin@blossom.example').strip().lower()
        first_name = os.environ.get('SEED_ADMIN_FIRST_NAME', 'Admin')
        last_name = os.environ.get('SEED_ADMIN_LAST_NAME', 'User')

        # 1. Organization
        org, org_created = Organization.objects.get_or_create(
            name=org_name,
        )
        self._log('Organization', org.name, org_created)

        # 2. Clinic
        clinic, clinic_created = Clinic.objects.get_or_create(
            organization=org,
            name=clinic_name,
            defaults={
                'timezone': 'America/New_York',
                'is_active': True,
                'sync_enabled': True,
                'sync_schedule_cron': '0 2 * * *',
            },
        )
        self._log('Clinic', clinic.name, clinic_created)

        # 3. Admin user (uid stays null until first Firebase sign-in)
        user, user_created = User.objects.get_or_create(
            email=admin_email,
            defaults={
                'first_name': first_name,
                'last_name': last_name,
                'is_active': True,
                'is_staff': True,
                'is_admin': True,
                'is_superuser': True,
            },
        )
        if user_created:
            user.set_unusable_password()
            user.save(update_fields=['password'])
        self._log('User', user.email, user_created)

        # 4. Membership
        membership, mem_created = ClinicUser.objects.get_or_create(
            clinic=clinic,
            user=user,
            defaults={'role': ClinicUser.ROLE_OWNER},
        )
        self._log('ClinicUser', f'{user.email} @ {clinic.name}', mem_created)

        # 5. CentralReach credentials (deferred until Step 6 delivers the model)
        cr_username = os.environ.get('CR_USERNAME', '').strip()
        cr_password = os.environ.get('CR_PASSWORD', '').strip()
        if cr_username and cr_password:
            try:
                from centralreach.models import CentralReachCredential  # type: ignore
                from centralreach.services.credential_vault import encrypt_password  # type: ignore
            except Exception:
                self.stdout.write(self.style.WARNING(
                    'CentralReachCredential model not yet available — skipping CR creds seed. '
                    '(This is expected before Step 6.)'
                ))
            else:
                cred, cred_created = CentralReachCredential.objects.update_or_create(
                    clinic=clinic,
                    defaults={
                        'email': cr_username,
                        'password_encrypted': encrypt_password(cr_password),
                        'app_id': os.environ.get('CR_APP_ID', 'blossomabaadmin'),
                    },
                )
                self._log('CentralReachCredential', f'clinic={clinic.name}', cred_created)
        else:
            self.stdout.write(self.style.WARNING(
                'CR_USERNAME / CR_PASSWORD not set — skipping CR credential seed.'
            ))

        self.stdout.write(self.style.SUCCESS('seed_dev_data complete.'))

    def _log(self, model: str, identity: str, created: bool) -> None:
        verb = 'CREATED' if created else 'EXISTED'
        style = self.style.SUCCESS if created else self.style.NOTICE
        self.stdout.write(style(f'  {model:<28} {verb:<8} {identity}'))
