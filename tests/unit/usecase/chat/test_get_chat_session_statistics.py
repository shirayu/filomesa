"""Tests for GetChatSessionStatisticsUseCase over messages written by the continuation persistence path."""

from __future__ import annotations

import uuid

import pytest

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.generation_record import GenerationResult, TokenUsage
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.usecase.chat.continuation_message_persistence import persist_continuation_message
from filomesa.usecase.chat.continue_assistant_message import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.chat.get_chat_session_statistics import (
    GetChatSessionStatisticsUseCase,
    GetChatSessionStatisticsUseCaseRequest,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.continue_assistant_message_helpers import seed_branch


def _result(total_tokens: int) -> GenerationResult:
    return GenerationResult(token_usage=TokenUsage(total_tokens=total_tokens))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("delete_source", "expected_count", "expected_tokens"),
    [(False, 2, 14), (True, 1, 4)],
    ids=["source-retained", "source-deleted"],
)
async def test_statistics_count_each_surviving_generation_once_after_a_retried_continuation(
    delete_source: bool,
    expected_count: int,
    expected_tokens: int,
) -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source = await seed_branch(uow, session_id=session_id, user_id=user_id)
    source.generation_result = _result(10)
    assert source.id is not None
    request = ContinueAssistantMessageUseCaseRequest(
        session_id=session_id,
        source_message_id=source.id,
        user_id=user_id,
        expected_revision=1,
        delete_source_after_continue=delete_source,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        chat_prompt_config=None,
    )

    for _attempt in range(2):
        await persist_continuation_message(
            uow=uow,
            request=request,
            source_message=source,
            full_content="Original prefix suffix",
            reasoning_content="",
            generation_request=None,
            generation_result=_result(4),
            generation_telemetry=None,
            delete_source_after_continue=delete_source,
        )

    response = await GetChatSessionStatisticsUseCase(uow).execute(
        GetChatSessionStatisticsUseCaseRequest(session_id=session_id, user_id=user_id)
    )

    assert response.statistics.generation_count == expected_count
    assert response.statistics.total_tokens == expected_tokens


@pytest.mark.asyncio
async def test_statistics_of_another_users_session_are_not_found() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    session_id = uuid.uuid4()
    await seed_branch(uow, session_id=session_id, user_id=uuid.uuid4())

    with pytest.raises(AppException) as exc_info:
        await GetChatSessionStatisticsUseCase(uow).execute(
            GetChatSessionStatisticsUseCaseRequest(session_id=session_id, user_id=uuid.uuid4())
        )

    assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND
