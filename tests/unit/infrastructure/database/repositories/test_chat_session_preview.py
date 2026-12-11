"""Preview loading contracts for the chat session list."""

from __future__ import annotations

import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.value_objects.identifiers import SessionId
from filomesa.infrastructure.database.repositories.chat_session_preview import ChatSessionPreviewMixin


def _text_part(text: str) -> dict[str, Any]:
    return {"type": "text", "text": text}


class _PreviewLoader(ChatSessionPreviewMixin):
    """Preview mixin bound to a session whose rows are supplied by the test."""

    def __init__(self, rows: list[tuple[SessionId, Any]]) -> None:
        result = MagicMock()
        result.all.return_value = rows
        self._db = AsyncMock()  # pyright: ignore[reportAttributeAccessIssue]  # the mixin declares _db as AsyncSession; the test supplies a double
        self._db.execute.return_value = result

    @property
    def execute_mock(self) -> AsyncMock:
        return self._db.execute  # pyright: ignore[reportAttributeAccessIssue,reportReturnType]  # reaching into the double to assert call behaviour


@pytest.mark.asyncio
async def test_no_session_ids_skips_the_query_entirely() -> None:
    """An empty session list must not emit a query that would match every row."""
    loader = _PreviewLoader([])

    assert await loader._load_previews([]) == {}  # pyright: ignore[reportPrivateUsage]  # the preview loader is the unit under test
    loader.execute_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_returns_the_oldest_preview_per_session() -> None:
    first = uuid.uuid4()
    second = uuid.uuid4()
    loader = _PreviewLoader(
        [
            (first, [_text_part("oldest for first")]),
            (first, [_text_part("newer for first")]),
            (second, [_text_part("only for second")]),
        ]
    )

    previews = await loader._load_previews([first, second])  # pyright: ignore[reportPrivateUsage]  # the preview loader is the unit under test

    assert previews[first] == "oldest for first"
    assert previews[second] == "only for second"


@pytest.mark.asyncio
async def test_a_session_with_unreadable_parts_is_omitted_rather_than_failing() -> None:
    """One corrupt row must not take down the whole session list."""
    healthy = uuid.uuid4()
    corrupt = uuid.uuid4()
    loader = _PreviewLoader(
        [
            (corrupt, ["not-a-part"]),
            (healthy, [_text_part("readable preview")]),
        ]
    )

    previews = await loader._load_previews([healthy, corrupt])  # pyright: ignore[reportPrivateUsage]  # the preview loader is the unit under test

    assert previews == {healthy: "readable preview"}


@pytest.mark.asyncio
async def test_a_session_whose_parts_yield_no_preview_is_omitted() -> None:
    empty_preview_session = uuid.uuid4()
    loader = _PreviewLoader([(empty_preview_session, [])])

    previews = await loader._load_previews([empty_preview_session])  # pyright: ignore[reportPrivateUsage]  # the preview loader is the unit under test

    assert previews == {}


@pytest.mark.asyncio
async def test_null_parts_are_treated_as_an_absent_preview() -> None:
    session_id = uuid.uuid4()
    loader = _PreviewLoader([(session_id, None)])

    previews = await loader._load_previews([session_id])  # pyright: ignore[reportPrivateUsage]  # the preview loader is the unit under test

    assert previews == {}
