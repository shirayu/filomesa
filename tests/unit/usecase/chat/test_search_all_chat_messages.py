"""Unit tests for SearchAllChatMessagesUseCase."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from filomesa.domain.errors.codes import ChatErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat.search_all_chat_messages import (
    SearchAllChatMessagesUseCase,
    SearchAllChatMessagesUseCaseRequest,
)
from tests.unit.stubs.chat_message_repositories import StubChatMessageQueryRepository
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class _RaisingSearchRepository(StubChatMessageQueryRepository):
    """Stub whose cross-session search fails with a caller-supplied error."""

    def __init__(self, error: Exception) -> None:
        super().__init__()
        self._error = error

    async def search_user_messages(
        self,
        user_id: uuid.UUID,
        query: list[str],
        role: MessageRole | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Any:
        raise self._error


class _TrackingUnitOfWork(StubUnitOfWork):
    """Stub UoW that records whether a transaction scope was opened."""

    def __init__(self) -> None:
        super().__init__()
        self.entered = False

    async def __aenter__(self) -> _TrackingUnitOfWork:
        self.entered = True
        await super().__aenter__()
        return self


def _uow_with_error(error: Exception) -> StubUnitOfWork:
    uow = StubUnitOfWork()
    uow._chat_message_query = _RaisingSearchRepository(error)  # pyright: ignore[reportPrivateUsage]  # stub internals are the seam for injecting a failing repository
    return uow


class TestSearchAllChatMessagesUseCase:
    @pytest.mark.parametrize(
        "query",
        [
            pytest.param([], id="no-terms"),
            pytest.param(["   "], id="whitespace-only-term"),
            pytest.param(["", "\t", "  "], id="several-blank-terms"),
        ],
    )
    @pytest.mark.asyncio
    async def test_rejects_an_empty_query_before_opening_a_transaction(self, query: list[str]) -> None:
        """A query with no searchable term must fail without touching the database."""
        uow = _TrackingUnitOfWork()
        usecase = SearchAllChatMessagesUseCase(uow)

        with pytest.raises(AppException) as exc_info:
            await usecase.execute(SearchAllChatMessagesUseCaseRequest(user_id=uuid.uuid4(), query=query))

        assert exc_info.value.error_code is ChatErrorCode.SEARCH_QUERY_EMPTY
        assert uow.entered is False

    @pytest.mark.asyncio
    async def test_propagates_domain_errors_without_relabelling_them(self) -> None:
        """An AppException from the repository keeps its own code instead of becoming SEARCH_FAILED."""
        raised = AppException(ServerErrorCode.INTERNAL_ERROR, "index unavailable")
        usecase = SearchAllChatMessagesUseCase(_uow_with_error(raised))

        with pytest.raises(AppException) as exc_info:
            await usecase.execute(SearchAllChatMessagesUseCaseRequest(user_id=uuid.uuid4(), query=["needle"]))

        assert exc_info.value is raised
        assert exc_info.value.error_code is ServerErrorCode.INTERNAL_ERROR

    @pytest.mark.asyncio
    async def test_wraps_unexpected_errors_as_search_failed_and_keeps_the_cause(self) -> None:
        raised = RuntimeError("connection reset")
        usecase = SearchAllChatMessagesUseCase(_uow_with_error(raised))

        with pytest.raises(AppException) as exc_info:
            await usecase.execute(SearchAllChatMessagesUseCaseRequest(user_id=uuid.uuid4(), query=["needle"]))

        assert exc_info.value.error_code is ChatErrorCode.SEARCH_FAILED
        assert exc_info.value.__cause__ is raised
        assert "connection reset" in (exc_info.value.message or "")

    @pytest.mark.asyncio
    async def test_forwards_trimmed_terms_to_the_repository(self) -> None:
        """Surrounding whitespace is stripped before the repository sees the terms."""
        uow = StubUnitOfWork()
        received: dict[str, Any] = {}

        async def capture_search(
            user_id: uuid.UUID,
            query: list[str],
            role: MessageRole | None = None,
            offset: int = 0,
            limit: int = 50,
        ) -> list[Any]:
            received["query"] = query
            received["role"] = role
            received["offset"] = offset
            received["limit"] = limit
            return []

        async def capture_count(
            user_id: uuid.UUID,
            query: list[str],
            role: MessageRole | None = None,
        ) -> int:
            received["count_query"] = query
            return 0

        uow.chat_message_search.search_user_messages = capture_search  # pyright: ignore[reportAttributeAccessIssue]  # stub method replaced to capture forwarded arguments
        uow.chat_message_search.count_user_search_results = capture_count  # pyright: ignore[reportAttributeAccessIssue]  # stub method replaced to capture forwarded arguments
        usecase = SearchAllChatMessagesUseCase(uow)

        response = await usecase.execute(
            SearchAllChatMessagesUseCaseRequest(
                user_id=uuid.uuid4(),
                query=["  needle  ", "", " haystack"],
                role=MessageRole.USER,
                offset=5,
                limit=10,
            )
        )

        assert received["query"] == ["needle", "haystack"]
        # The count must be scoped by the same terms as the page it describes.
        assert received["count_query"] == ["needle", "haystack"]
        assert received["role"] is MessageRole.USER
        assert received["offset"] == 5
        assert received["limit"] == 10
        assert response.results == []
        assert response.total_count == 0
