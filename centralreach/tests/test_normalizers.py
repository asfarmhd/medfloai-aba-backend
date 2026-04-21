"""
Pure-function tests for the normalizers. No DB / no network.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from centralreach.scraper.normalizers import (
    normalize_authorization_summary_rows,
    normalize_client_basics,
    normalize_client_list_row,
    normalize_insurance_rows,
    normalize_metadata,
)
from .fixtures import (
    AUTHORIZATION_BY_PAYOR_SAMPLE,
    CLIENT_BASICS_SAMPLE,
    CLIENT_LIST_ROW,
    INSURANCE_SAMPLE,
    METADATA_SAMPLE,
)


def test_normalize_client_list_row_basic():
    out = normalize_client_list_row(CLIENT_LIST_ROW)
    assert out['cr_client_id'] == 4836808
    assert out['first_name'] == 'Adrian'
    assert out['last_name'] == 'Middlebrooks'
    assert out['is_active'] is True
    assert out['guardian_first_name'] == 'Breunna'
    assert out['guardian_last_name'] == 'Middlebrooks'
    assert out['raw_basics'] == CLIENT_LIST_ROW


def test_normalize_client_basics_parses_dob_parts():
    out = normalize_client_basics(CLIENT_BASICS_SAMPLE)
    assert out['first_name'] == 'Adrian'
    assert out['last_name'] == 'Middlebrooks'
    assert out['dob'] == date(2020, 12, 19)
    assert out['gender'] == 'Male'
    assert out['guardian_phone'] == '7068854586'
    # raw_basics preserves the whole payload for re-normalization later.
    assert out['raw_basics']['contactBasics']['birthDateYear'] == '2020'


def test_normalize_insurance_rows():
    rows = normalize_insurance_rows(INSURANCE_SAMPLE)
    assert len(rows) == 1
    ins = rows[0]
    assert ins['cr_insurance_id'] == 3889344
    assert ins['payer_name'] == 'Amerigroup Real Solutions'
    assert ins['policy_number'] == '222118545637'
    assert ins['auth_exists'] is True
    assert ins['effective_date'] == date(2026, 4, 1)
    assert ins['verification_status'] == 'Unverified'


def test_normalize_metadata_handles_duplicates_and_values():
    out = normalize_metadata(METADATA_SAMPLE)
    custom = out['custom_fields']
    assert 'Previous Therapy History' in custom
    # Two "Behaviors of Concern" entries — one gets a suffix so we don't lose it.
    assert 'Behaviors of Concern' in custom
    assert 'Behaviors of Concern (2)' in custom
    # Input values come through.
    assert custom['State Tax ID'] == '86-1811180'


def test_normalize_authorization_summary_filters_aggregate_row():
    rows = normalize_authorization_summary_rows(AUTHORIZATION_BY_PAYOR_SAMPLE)
    # Aggregate-total row (no PayorName) is filtered out; 2 real payors remain.
    assert len(rows) == 2
    trillium = next(r for r in rows if r['payor_name'] == 'Trillium Health Resources')
    assert trillium['cr_payor_id'] == 27307
    assert trillium['units_authorized'] == Decimal('500')
    assert trillium['units_remaining'] == Decimal('312')
    assert trillium['units_used'] == Decimal('188')
    assert trillium['hours_authorized'] == Decimal('125.5')
    assert trillium['weeks'] == Decimal('52.57')
    # raw preserved for re-normalization.
    assert trillium['raw']['PayorName'] == 'Trillium Health Resources'
