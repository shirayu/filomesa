"""Telemetry persistence tests for ContinueAssistantMessageUseCase."""

from __future__ import annotations

import uuid
from unittest.mock import MagicMock

import pytest

from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.usecase.chat.continue_assistant_message import ContinueAssistantMessageUseCaseRequest
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.continue_assistant_message_helpers import (
    consume,
    make_usecase,
    metadata_payloads,
    provider_generation_telemetry_payload,
    seed_branch,
    stream_with_metadata_payload,
)


@pytest.mark.asyncio
async def test_continue_assistant_message_persists_part_telemetry_with_saved_part_id() -> None:
    """Continuation persistence keeps part_telemetry references aligned to saved parts."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    answer_part_id = uuid.uuid4()

    provider.stream_chat_from_messages.side_effect = stream_with_metadata_payload(
        telemetry=provider_generation_telemetry_payload(answer_part_id=answer_part_id)
    )
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=1,
            edited_content="Edited prefix",
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )
    chunks = await consume(response.completion)

    generated = await _get_generated_sibling(
        uow, session_id, source_assistant.id, source_assistant.parent_chat_message_id
    )
    assert generated.parts[0].id == answer_part_id
    assert generated.generation_telemetry is not None
    assert generated.generation_telemetry.part_telemetry is not None
    assert set(generated.generation_telemetry.part_telemetry) == {str(answer_part_id)}
    final_metadata = metadata_payloads(chunks)[-1]
    assert set(final_metadata["generation_telemetry"]["part_telemetry"]) == {str(answer_part_id)}


@pytest.mark.asyncio
async def test_continue_assistant_message_drops_transition_telemetry_for_unsaved_parts() -> None:
    """Continuation persistence does not save transition refs for parts that are not saved."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    reasoning_part_id = uuid.uuid4()
    answer_part_id = uuid.uuid4()

    provider.stream_chat_from_messages.side_effect = stream_with_metadata_payload(
        telemetry=provider_generation_telemetry_payload(
            answer_part_id=answer_part_id,
            reasoning_part_id=reasoning_part_id,
            include_reasoning_part=True,
            include_reasoning_transition=True,
        )
    )
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=1,
            edited_content="Edited prefix",
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )
    chunks = await consume(response.completion)

    generated = await _get_generated_sibling(
        uow, session_id, source_assistant.id, source_assistant.parent_chat_message_id
    )
    assert generated.parts[0].id == answer_part_id
    assert generated.generation_telemetry is not None
    assert generated.generation_telemetry.part_telemetry is not None
    assert set(generated.generation_telemetry.part_telemetry) == {str(answer_part_id)}
    assert generated.generation_telemetry.transition_telemetry is None
    final_metadata = metadata_payloads(chunks)[-1]
    assert set(final_metadata["generation_telemetry"]["part_telemetry"]) == {str(answer_part_id)}
    assert "transition_telemetry" not in final_metadata["generation_telemetry"]


@pytest.mark.asyncio
async def test_continue_assistant_message_preserves_message_level_telemetry_when_provider_has_no_part_refs() -> None:
    """Message-level telemetry survives when backend assigns the saved text part id."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_with_metadata_payload(
        telemetry=provider_generation_telemetry_payload(
            include_answer_part=False,
            time_to_first_token_ms=88,
        )
    )
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=1,
            edited_content="Edited prefix",
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )
    chunks = await consume(response.completion)

    generated = await _get_generated_sibling(
        uow, session_id, source_assistant.id, source_assistant.parent_chat_message_id
    )
    assert generated.parts[0].id is not None
    assert generated.generation_telemetry is not None
    assert generated.generation_telemetry.time_to_first_token_ms == 88
    assert generated.generation_telemetry.part_telemetry is None
    assert generated.generation_telemetry.transition_telemetry is None
    final_metadata = metadata_payloads(chunks)[-1]
    assert final_metadata["generation_telemetry"] == {"time_to_first_token_ms": 88}


async def _get_generated_sibling(
    uow: StubUnitOfWork,
    session_id: uuid.UUID,
    source_message_id: uuid.UUID,
    parent_message_id: uuid.UUID | None,
):
    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    generated = [
        message
        for message in saved_messages
        if message.role == MessageRole.ASSISTANT
        and message.id != source_message_id
        and message.parent_chat_message_id == parent_message_id
    ]
    assert len(generated) == 1
    return generated[0]
