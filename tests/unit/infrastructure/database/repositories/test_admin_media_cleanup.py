"""Unit tests for admin media cleanup SQL helper branches."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import literal

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.media_asset_cleanup_repository import (
    AdminMediaAssetListFilters,
    AdminMediaAssetSort,
    AdminMediaReferenceStatus,
)
from filomesa.domain.value_objects.media_asset import MediaAssetState
from filomesa.infrastructure.database.repositories.admin_media_cleanup import (
    _admin_asset_order,
    _admin_asset_reference_where,
    _admin_asset_where,
    _encode_cursor,
)
from filomesa.usecase.media.pagination_cursor import decode_offset_cursor, encode_offset_cursor


@pytest.mark.parametrize(
    "filters, expected_count",
    [
        (AdminMediaAssetListFilters(), 0),
        (AdminMediaAssetListFilters(media_asset_ids=(uuid.uuid4(),)), 1),
        (AdminMediaAssetListFilters(owner_user_id=uuid.uuid4()), 1),
        (AdminMediaAssetListFilters(state=MediaAssetState.PERSISTENT), 1),
        (AdminMediaAssetListFilters(created_before=datetime(2026, 1, 1, tzinfo=UTC)), 1),
        (AdminMediaAssetListFilters(created_after=datetime(2025, 1, 1, tzinfo=UTC)), 1),
    ],
)
def test_admin_asset_where_adds_clause_for_each_filter(
    filters: AdminMediaAssetListFilters,
    expected_count: int,
) -> None:
    assert len(_admin_asset_where(filters)) == expected_count


@pytest.mark.parametrize(
    "reference_status, expected_count",
    [
        (AdminMediaReferenceStatus.IN_USE, 1),
        (AdminMediaReferenceStatus.UNREFERENCED, 1),
        (None, 0),
    ],
)
def test_admin_asset_reference_where_adds_status_clause(
    reference_status: AdminMediaReferenceStatus | None,
    expected_count: int,
) -> None:
    filters = AdminMediaAssetListFilters(reference_status=reference_status)

    assert len(_admin_asset_reference_where(filters, literal(1))) == expected_count


@pytest.mark.parametrize(
    "sort, expected_fragment",
    [
        (AdminMediaAssetSort.CREATED_ASC, "media_assets.created_at ASC"),
        (AdminMediaAssetSort.CREATED_DESC, "media_assets.created_at DESC"),
        (AdminMediaAssetSort.SIZE_DESC, "DESC"),
        (AdminMediaAssetSort.SIZE_ASC, "ASC"),
    ],
)
def test_admin_asset_order_handles_each_sort(sort: AdminMediaAssetSort, expected_fragment: str) -> None:
    order = _admin_asset_order(sort, literal(1))

    assert len(order) == 2
    assert expected_fragment in str(order[0])


@pytest.mark.parametrize(
    "cursor, expected_offset",
    [
        (None, 0),
        ("offset:5", 5),
    ],
)
def test_decode_offset_cursor_handles_absent_and_valid_offsets(
    cursor: str | None,
    expected_offset: int,
) -> None:
    assert decode_offset_cursor(cursor) == expected_offset


@pytest.mark.parametrize("cursor", ["not-a-cursor", "offset:-4"])
def test_decode_offset_cursor_rejects_invalid_and_negative_offsets(cursor: str) -> None:
    with pytest.raises(AppException) as exc_info:
        decode_offset_cursor(cursor)

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_encode_cursor_uses_offset_prefix() -> None:
    assert _encode_cursor(12) == "offset:12"


def test_encode_offset_cursor_uses_offset_prefix() -> None:
    assert encode_offset_cursor(12) == "offset:12"
