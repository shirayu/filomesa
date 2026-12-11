"""Integration tests for cross-session (user-scoped) chat message search.

Split from test_search_chat_messages.py: these cover SearchAllChatMessagesUseCase,
which searches every session owned by a user, rather than a single session.
"""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.database.models import User
from filomesa.usecase.chat.search_all_chat_messages import (
    SearchAllChatMessagesUseCase,
    SearchAllChatMessagesUseCaseRequest,
)
from tests.integration.conftest import create_test_user
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.unit.stubs.message_factory import make_text_message


@pytest.mark.asyncio
async def test_cross_session_search_is_user_scoped_and_paginates_with_context(
    db_session: AsyncSession,
    db_user: User,
) -> None:
    """Cross-session search must not depend on loaded sessions or leak another user."""
    owner_id = db_user.id
    assert owner_id is not None
    foreign_id = await create_test_user(db_session)
    now = datetime(2024, 2, 1, tzinfo=UTC)

    def session_factory() -> AsyncSession:
        return db_session

    uow = create_runtime_write_uow(session_factory)
    owner_session = uuid.uuid4()
    owner_session_two = uuid.uuid4()
    foreign_session = uuid.uuid4()
    async with uow:
        for session_id, user_id, title in (
            (owner_session, owner_id, "Owner one"),
            (owner_session_two, owner_id, "Owner two"),
            (foreign_session, foreign_id, "Foreign"),
        ):
            await uow.chat_session_command.create_session(
                ChatSession(
                    id=session_id,
                    user_id=user_id,
                    title=title,
                    created_at=now,
                    last_activity=now,
                )
            )
        first = make_text_message(
            MessageRole.USER,
            "needle first",
            message_id=uuid.uuid4(),
            session_id=owner_session,
            user_id=owner_id,
        )
        first.created_at = now
        second = make_text_message(
            MessageRole.ASSISTANT,
            "needle second",
            message_id=uuid.uuid4(),
            session_id=owner_session_two,
            user_id=owner_id,
        )
        second.created_at = now.replace(hour=1)
        foreign = make_text_message(
            MessageRole.USER,
            "needle foreign",
            message_id=uuid.uuid4(),
            session_id=foreign_session,
            user_id=foreign_id,
        )
        foreign.created_at = now.replace(hour=2)
        for message, session_id in ((first, owner_session), (second, owner_session_two), (foreign, foreign_session)):
            await uow.chat_message_command.add_session_message(session_id, message)
        await uow.commit()

    usecase = SearchAllChatMessagesUseCase(uow)
    result = await usecase.execute(
        SearchAllChatMessagesUseCaseRequest(user_id=owner_id, query=["needle"], offset=0, limit=1)
    )
    assert result.total_count == 2
    assert [item.message.text_content for item in result.results] == ["needle second"]
    assert result.results[0].session_title == "Owner two"

    page = await usecase.execute(
        SearchAllChatMessagesUseCaseRequest(user_id=owner_id, query=["needle"], offset=1, limit=1)
    )
    assert [item.message.text_content for item in page.results] == ["needle first"]


@pytest.mark.asyncio
async def test_cross_session_search_treats_like_metacharacters_as_literal(
    db_session: AsyncSession,
    db_user: User,
) -> None:
    """Percent and underscore in a query must not become SQL wildcards."""
    user_id = db_user.id
    assert user_id is not None
    session_id = uuid.uuid4()

    def session_factory() -> AsyncSession:
        return db_session

    uow = create_runtime_write_uow(session_factory)
    async with uow:
        await uow.chat_session_command.create_session(
            ChatSession(
                id=session_id,
                user_id=user_id,
                title="Literal",
                created_at=datetime.now(UTC),
                last_activity=datetime.now(UTC),
            )
        )
        message = make_text_message(
            MessageRole.USER,
            "100% literal_value path\\value",
            message_id=uuid.uuid4(),
            session_id=session_id,
            user_id=user_id,
        )
        message.created_at = datetime.now(UTC)
        await uow.chat_message_command.add_session_message(session_id, message)
        wildcard_match = make_text_message(
            MessageRole.USER,
            "100x literalXvalue pathXvalue",
            message_id=uuid.uuid4(),
            session_id=session_id,
            user_id=user_id,
        )
        wildcard_match.created_at = datetime.now(UTC)
        await uow.chat_message_command.add_session_message(session_id, wildcard_match)
        await uow.commit()

    usecase = SearchAllChatMessagesUseCase(uow)
    percent = await usecase.execute(SearchAllChatMessagesUseCaseRequest(user_id=user_id, query=["100%"], limit=10))
    underscore = await usecase.execute(
        SearchAllChatMessagesUseCaseRequest(user_id=user_id, query=["literal_value"], limit=10)
    )
    backslash = await usecase.execute(
        SearchAllChatMessagesUseCaseRequest(user_id=user_id, query=[r"path\value"], limit=10)
    )
    assert percent.total_count == 1
    assert underscore.total_count == 1
    assert backslash.total_count == 1


@pytest.mark.asyncio
async def test_cross_session_search_role_filter_excludes_other_roles(
    db_session: AsyncSession,
    db_user: User,
) -> None:
    """A role filter must narrow cross-session hits without dropping the matching term."""
    owner_id = db_user.id
    assert owner_id is not None
    now = datetime(2024, 3, 1, tzinfo=UTC)

    def session_factory() -> AsyncSession:
        return db_session

    uow = create_runtime_write_uow(session_factory)
    asked_session = uuid.uuid4()
    answered_session = uuid.uuid4()
    async with uow:
        for session_id, title in ((asked_session, "Asked session"), (answered_session, "Answered session")):
            await uow.chat_session_command.create_session(
                ChatSession(
                    id=session_id,
                    user_id=owner_id,
                    title=title,
                    created_at=now,
                    last_activity=now,
                )
            )
        asked = make_text_message(
            MessageRole.USER,
            "needle asked by the user",
            message_id=uuid.uuid4(),
            session_id=asked_session,
            user_id=owner_id,
        )
        asked.created_at = now
        answered = make_text_message(
            MessageRole.ASSISTANT,
            "needle answered by the assistant",
            message_id=uuid.uuid4(),
            session_id=answered_session,
            user_id=owner_id,
        )
        answered.created_at = now.replace(hour=1)
        for message, session_id in ((asked, asked_session), (answered, answered_session)):
            await uow.chat_message_command.add_session_message(session_id, message)
        await uow.commit()

    usecase = SearchAllChatMessagesUseCase(uow)

    unfiltered = await usecase.execute(
        SearchAllChatMessagesUseCaseRequest(user_id=owner_id, query=["needle"], limit=10)
    )
    assert unfiltered.total_count == 2

    user_only = await usecase.execute(
        SearchAllChatMessagesUseCaseRequest(user_id=owner_id, query=["needle"], role=MessageRole.USER, limit=10)
    )
    assert user_only.total_count == 1
    assert [item.message.text_content for item in user_only.results] == ["needle asked by the user"]

    assistant_only = await usecase.execute(
        SearchAllChatMessagesUseCaseRequest(user_id=owner_id, query=["needle"], role=MessageRole.ASSISTANT, limit=10)
    )
    assert assistant_only.total_count == 1
    assert [item.message.text_content for item in assistant_only.results] == ["needle answered by the assistant"]


@pytest.mark.asyncio
async def test_cross_session_search_matches_session_title_with_representative_message(
    db_session: AsyncSession,
    db_user: User,
) -> None:
    """A session whose title matches but has no matching message content is still one hit."""
    owner_id = db_user.id
    assert owner_id is not None
    now = datetime(2024, 4, 1, tzinfo=UTC)

    def session_factory() -> AsyncSession:
        return db_session

    uow = create_runtime_write_uow(session_factory)
    title_only_session = uuid.uuid4()
    content_session = uuid.uuid4()
    async with uow:
        await uow.chat_session_command.create_session(
            ChatSession(
                id=title_only_session,
                user_id=owner_id,
                title="Project Orion",
                created_at=now,
                last_activity=now,
            )
        )
        await uow.chat_session_command.create_session(
            ChatSession(
                id=content_session,
                user_id=owner_id,
                title="Unrelated",
                created_at=now,
                last_activity=now,
            )
        )
        older = make_text_message(
            MessageRole.USER,
            "unrelated content one",
            message_id=uuid.uuid4(),
            session_id=title_only_session,
            user_id=owner_id,
        )
        older.created_at = now
        newer = make_text_message(
            MessageRole.ASSISTANT,
            "unrelated content two",
            message_id=uuid.uuid4(),
            session_id=title_only_session,
            user_id=owner_id,
        )
        newer.created_at = now.replace(hour=1)
        content_match = make_text_message(
            MessageRole.USER,
            "orion appears in content too",
            message_id=uuid.uuid4(),
            session_id=content_session,
            user_id=owner_id,
        )
        content_match.created_at = now.replace(hour=2)
        for message, session_id in (
            (older, title_only_session),
            (newer, title_only_session),
            (content_match, content_session),
        ):
            await uow.chat_message_command.add_session_message(session_id, message)
        await uow.commit()

    usecase = SearchAllChatMessagesUseCase(uow)
    result = await usecase.execute(SearchAllChatMessagesUseCaseRequest(user_id=owner_id, query=["orion"], limit=10))

    assert result.total_count == 2
    by_session = {item.message.session_id: item for item in result.results}
    assert by_session[content_session].message.text_content == "orion appears in content too"
    title_hit = by_session[title_only_session]
    assert title_hit.session_title == "Project Orion"
    assert title_hit.message.text_content == "unrelated content two"
