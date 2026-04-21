"""
Pagination helpers.

Our API convention is 1-indexed `page` + `page_size` query params. The response
envelope's `pagination` block is what the frontend reads. We expose a thin
helper rather than DRF's pagination classes so views stay explicit.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

from django.core.paginator import Paginator, EmptyPage


DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 200


@dataclass
class PaginationMeta:
    total: int
    page: int
    page_size: int
    total_pages: int

    def to_dict(self) -> dict[str, int]:
        return {
            'total': self.total,
            'page': self.page,
            'page_size': self.page_size,
            'total_pages': self.total_pages,
        }


def parse_page_params(request, *, default_page_size: int = DEFAULT_PAGE_SIZE) -> tuple[int, int]:
    """Pull `page` + `page_size` from the request, clamped to sane bounds."""
    try:
        page = max(1, int(request.query_params.get('page', 1)))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = int(request.query_params.get('page_size', default_page_size))
    except (TypeError, ValueError):
        page_size = default_page_size
    page_size = max(1, min(page_size, MAX_PAGE_SIZE))
    return page, page_size


def paginate(queryset_or_seq: Any, page: int, page_size: int) -> tuple[Sequence[Any], PaginationMeta]:
    """Return (items_on_page, pagination_meta).

    Works on both Django querysets and plain sequences.
    """
    paginator = Paginator(queryset_or_seq, page_size)
    try:
        page_obj = paginator.page(page)
    except EmptyPage:
        return [], PaginationMeta(
            total=paginator.count,
            page=page,
            page_size=page_size,
            total_pages=paginator.num_pages if paginator.count else 0,
        )
    return list(page_obj.object_list), PaginationMeta(
        total=paginator.count,
        page=page_obj.number,
        page_size=page_size,
        total_pages=paginator.num_pages,
    )
