from __future__ import annotations

from rest_framework import status

from core.responses import build_error, build_response


def test_build_response_success_envelope():
    r = build_response({'clinics': [{'id': 1}]})
    assert r.status_code == 200
    assert r.data == {'success': True, 'clinics': [{'id': 1}]}


def test_build_response_with_pagination():
    r = build_response(
        {'clients': []},
        pagination={'total': 0, 'page': 1, 'page_size': 25, 'total_pages': 0},
    )
    assert r.data['success'] is True
    assert r.data['pagination'] == {'total': 0, 'page': 1, 'page_size': 25, 'total_pages': 0}


def test_build_error_envelope():
    r = build_error('Nope', status_code=status.HTTP_404_NOT_FOUND, code='not_found')
    assert r.status_code == 404
    assert r.data == {'success': False, 'error': {'detail': 'Nope', 'code': 'not_found'}}
