"""
Tests for core/pagination.py — no DB needed.
"""
from __future__ import annotations

from core.pagination import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    PaginationMeta,
    paginate,
    parse_page_params,
)


class FakeRequest:
    def __init__(self, **qp):
        self.query_params = qp


def test_parse_page_params_defaults():
    page, page_size = parse_page_params(FakeRequest())
    assert page == 1
    assert page_size == DEFAULT_PAGE_SIZE


def test_parse_page_params_clamps_max():
    page, page_size = parse_page_params(FakeRequest(page='3', page_size='10000'))
    assert page == 3
    assert page_size == MAX_PAGE_SIZE


def test_parse_page_params_min_bounds():
    page, page_size = parse_page_params(FakeRequest(page='-5', page_size='0'))
    assert page == 1
    assert page_size == 1


def test_parse_page_params_garbage():
    page, page_size = parse_page_params(FakeRequest(page='foo', page_size='bar'))
    assert page == 1
    assert page_size == DEFAULT_PAGE_SIZE


def test_paginate_sequence_returns_correct_slice_and_meta():
    data = list(range(1, 11))  # [1..10]
    items, meta = paginate(data, page=2, page_size=3)
    assert items == [4, 5, 6]
    assert isinstance(meta, PaginationMeta)
    assert meta.to_dict() == {'total': 10, 'page': 2, 'page_size': 3, 'total_pages': 4}


def test_paginate_empty_page_returns_empty_with_meta():
    data = list(range(5))
    items, meta = paginate(data, page=99, page_size=10)
    assert items == []
    assert meta.total == 5
