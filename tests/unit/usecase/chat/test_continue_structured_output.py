"""Continuation is rejected under or of structured output (response_format json_object / json_schema)."""

from __future__ import annotations

import uuid
from typing import Any
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.usecase.chat.continue_assistant_message_contract import (
    ContinueAssistantMessageUseCaseRequest,
    ProviderRequestPatch,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.continue_assistant_message_helpers import (
    consume,
    make_usecase,
    seed_branch,
    stream_delta_factory,
)

JSON_OBJECT: dict[str, Any] = {"type": "json_object"}
JSON_SCHEMA: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {"name": "response", "schema": {"type": "object"}},
}


async def _execute(
    *,
    composer_format: dict[str, Any] | None = None,
    patch_format: dict[str, Any] | None = None,
    source_format: dict[str, Any] | None = None,
) -> MagicMock:
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" more")
    usecase = make_usecase(uow, provider)
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assert source.id is not None
    if source_format is not None:
        source.generation_request = GenerationRequestSnapshot(
            chat_params=ChatParams.model_validate({"response_format": source_format})
        )
    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source.id,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams.model_validate({"response_format": composer_format} if composer_format else {}),
            assistant_message_id=uuid.uuid4(),
            provider_request_patch=(
                ProviderRequestPatch(params=ChatParams.model_validate({"response_format": patch_format}))
                if patch_format
                else None
            ),
            chat_prompt_config=None,
        )
    )
    await consume(response.completion)
    return provider


@pytest.mark.asyncio
@pytest.mark.parametrize("response_format", [JSON_OBJECT, JSON_SCHEMA])
@pytest.mark.parametrize("origin", ["composer", "patch", "source"])
async def test_continue_rejects_structured_output(origin: str, response_format: dict[str, Any]) -> None:
    kwargs: dict[str, Any] = {f"{origin}_format": response_format}

    with pytest.raises(AppException) as error:
        await _execute(**kwargs)

    assert error.value.error_code is ValidationErrorCode.FIELD_INVALID


@pytest.mark.asyncio
@pytest.mark.parametrize("origin", ["composer", "source"])
async def test_continue_allows_text_response_format(origin: str) -> None:
    provider = await _execute(**{f"{origin}_format": {"type": "text"}})

    provider.stream_chat_from_messages.assert_called_once()


@pytest.mark.asyncio
async def test_continue_allows_unspecified_response_format_and_missing_generation_record() -> None:
    provider = await _execute()

    provider.stream_chat_from_messages.assert_called_once()
