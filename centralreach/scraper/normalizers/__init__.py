"""
Pure functions: raw CR payload → model-kwargs.

Each extractor in centralreach.scraper.clients returns raw dicts. These
normalizers translate them into the shape our Django models expect
(camelCase → snake_case for /crxapi/, PascalCase → snake_case for /api/).

All functions are side-effect free — they must NOT touch the DB. The sync
orchestrator is responsible for the upsert step.
"""
from .clients_list import normalize_client_list_row
from .client_basics import normalize_client_basics
from .insurance import normalize_insurance_rows
from .metadata import normalize_metadata
from .care_team import normalize_care_team_rows
from .authorizations import normalize_authorization_summary_rows
from .appointments import normalize_appointment_rows
from .billing import normalize_billing_entry_rows

__all__ = [
    'normalize_client_list_row',
    'normalize_client_basics',
    'normalize_insurance_rows',
    'normalize_metadata',
    'normalize_care_team_rows',
    'normalize_authorization_summary_rows',
    'normalize_appointment_rows',
    'normalize_billing_entry_rows',
]
