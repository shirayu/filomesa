"""Statement-building guards for chat message search.

These exercise the repository's own defensive contract. The use cases reject an
empty query before reaching the repository, so the guard below is only
reachable by calling the mixin directly -- which is exactly why it is pinned
here rather than left to an unreachable branch.
"""

from __future__ import annotations

import uuid

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.message_search_target import MessageSearchTarget
from filomesa.infrastructure.database.repositories.chat_message_search import ChatMessageSearchMixin


@pytest.fixture
def search_mixin() -> ChatMessageSearchMixin:
    return ChatMessageSearchMixin()


@pytest.mark.parametrize(
    "query",
    [
        pytest.param([], id="no-terms"),
        pytest.param(["   "], id="whitespace-only-term"),
        pytest.param(["", "\t"], id="several-blank-terms"),
    ],
)
def test_user_search_statement_refuses_a_query_without_searchable_terms(
    search_mixin: ChatMessageSearchMixin,
    query: list[str],
) -> None:
    """An unbounded scan must never be built from a query that matches everything."""
    with pytest.raises(AppException) as exc_info:
        search_mixin._build_user_search_candidates(uuid.uuid4(), query, None)  # pyright: ignore[reportPrivateUsage]  # the statement builder is the unit under test

    assert exc_info.value.error_code is ServerErrorCode.INTERNAL_ERROR


@pytest.mark.parametrize(
    "query",
    [
        pytest.param([], id="no-terms"),
        pytest.param(["   "], id="whitespace-only-term"),
    ],
)
def test_session_search_statement_refuses_a_query_without_searchable_terms(
    search_mixin: ChatMessageSearchMixin,
    query: list[str],
) -> None:
    with pytest.raises(AppException) as exc_info:
        search_mixin._build_search_stmt(  # pyright: ignore[reportPrivateUsage]  # the statement builder is the unit under test
            uuid.uuid4(),
            query,
            None,
            MessageSearchTarget.CONTENT,
        )

    assert exc_info.value.error_code is ServerErrorCode.INTERNAL_ERROR


def test_user_search_statement_adds_a_role_predicate_only_when_a_role_is_given(
    search_mixin: ChatMessageSearchMixin,
) -> None:
    """The role filter must reach SQL rather than being applied after the fact."""
    user_id = uuid.uuid4()

    unfiltered = search_mixin._build_user_search_candidates(  # pyright: ignore[reportPrivateUsage]  # the statement builder is the unit under test
        user_id,
        ["needle"],
        None,
    )
    filtered = search_mixin._build_user_search_candidates(  # pyright: ignore[reportPrivateUsage]  # the statement builder is the unit under test
        user_id,
        ["needle"],
        MessageRole.USER,
    )

    # Compare the predicates only: chat_messages.role also appears in the
    # selected column list, so a whole-statement match would always succeed.
    unfiltered_where = str(unfiltered.whereclause)
    filtered_where = str(filtered.whereclause)

    assert "chat_messages.role" not in unfiltered_where
    assert "chat_messages.role =" in filtered_where
