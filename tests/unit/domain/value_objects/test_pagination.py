"""Tests for PaginationParams value object."""

import pytest

from filomesa.domain.constants import PaginationSettings
from filomesa.domain.value_objects.pagination import PaginationParams


def test_create_uses_defaults_when_values_are_none() -> None:
    pagination = PaginationParams.create(offset=None, limit=None)

    assert pagination.offset == PaginationSettings.MIN_OFFSET
    assert pagination.limit == PaginationSettings.DEFAULT_LIMIT


def test_create_clamps_negative_offset_to_minimum() -> None:
    pagination = PaginationParams.create(offset=-1, limit=25)

    assert pagination.offset == PaginationSettings.MIN_OFFSET
    assert pagination.limit == 25


@pytest.mark.parametrize("limit", [0, -1])
def test_create_replaces_non_positive_limit_with_default(limit: int) -> None:
    pagination = PaginationParams.create(offset=10, limit=limit)

    assert pagination.offset == 10
    assert pagination.limit == PaginationSettings.DEFAULT_LIMIT


def test_create_clamps_limit_to_maximum() -> None:
    pagination = PaginationParams.create(offset=10, limit=PaginationSettings.MAX_LIMIT + 1)

    assert pagination.offset == 10
    assert pagination.limit == PaginationSettings.MAX_LIMIT


def test_create_keeps_valid_values() -> None:
    pagination = PaginationParams.create(offset=20, limit=50)

    assert pagination.offset == 20
    assert pagination.limit == 50


def test_next_page_advances_by_limit() -> None:
    pagination = PaginationParams(offset=20, limit=50)

    next_page = pagination.next_page()

    assert next_page.offset == 70
    assert next_page.limit == 50


def test_previous_page_moves_back_by_limit() -> None:
    pagination = PaginationParams(offset=70, limit=50)

    previous_page = pagination.previous_page()

    assert previous_page.offset == 20
    assert previous_page.limit == 50


def test_previous_page_does_not_go_below_minimum_offset() -> None:
    pagination = PaginationParams(offset=20, limit=50)

    previous_page = pagination.previous_page()

    assert previous_page.offset == PaginationSettings.MIN_OFFSET
    assert previous_page.limit == 50


@pytest.mark.parametrize(
    ("offset", "expected"),
    [
        (PaginationSettings.MIN_OFFSET, False),
        (PaginationSettings.MIN_OFFSET + 1, True),
    ],
)
def test_has_previous_page_depends_on_offset(offset: int, expected: bool) -> None:
    pagination = PaginationParams(offset=offset, limit=50)

    assert pagination.has_previous_page() is expected


@pytest.mark.parametrize(
    ("offset", "limit", "total_count", "expected"),
    [
        (0, 50, 51, True),
        (0, 50, 50, False),
        (50, 50, 100, False),
        (50, 50, 99, False),
    ],
)
def test_has_next_page_uses_offset_limit_boundary(offset: int, limit: int, total_count: int, expected: bool) -> None:
    pagination = PaginationParams(offset=offset, limit=limit)

    assert pagination.has_next_page(total_count) is expected
