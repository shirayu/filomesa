"""Edge-case tests for ContinueAssistantMessageUseCase."""

from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.entities.media_asset import MediaAsset
from filomesa.domain.errors.codes import ChatErrorCode, ProviderErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent, StreamErrorEvent
from filomesa.domain.value_objects.content_part import ContentPartType, ImagePart, TextPart
from filomesa.domain.value_objects.durable_action_contract import ContinueActionTarget
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind
from filomesa.domain.value_objects.media_asset import MediaPurpose, MediaVariantKind
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_metadata import CapabilitySupport, ModelCapabilities
from filomesa.domain.value_objects.provider_message import ProviderImagePart
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.domain.value_objects.provider_request_patch_mode import ProviderRequestPatchMode
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.presentation.streaming import serialize_chat_stream_event
from filomesa.usecase.chat.continue_assistant_message import (
    ContinueAssistantMessageUseCase,
    ContinueAssistantMessageUseCaseRequest,
)
from filomesa.usecase.chat.continue_assistant_message_contract import (
    ProviderRequestPatch,
    ProviderRequestPatchMessage,
)
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.continue_assistant_message_helpers import (
    consume,
    make_session,
    make_usecase,
    metadata_payloads,
    seed_branch,
    stream_delta_factory,
    stream_with_deltas,
    text_message,
)

_NEVER_YIELDS = False
"""Named false flag so a never-taken `yield` still type-checks as a live generator body."""


@pytest.mark.asyncio
async def test_continue_assistant_message_replaces_provider_messages_when_patch_mode_is_replace() -> None:
    """Workflow replace mode uses provider-only messages instead of constructed chat history."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" generated")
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
            provider_request_patch=ProviderRequestPatch(
                request_messages=[
                    ProviderRequestPatchMessage(
                        role=MessageRole.USER,
                        parts=[TextPart(type=ContentPartType.TEXT, text="replacement user")],
                    )
                ],
                request_messages_mode=ProviderRequestPatchMode.REPLACE,
            ),
            chat_prompt_config=None,
        )
    )
    await consume(response.completion)

    provider_messages = provider.stream_chat_from_messages.call_args.kwargs["messages"]
    assert [message.text_content for message in provider_messages] == ["replacement user"]


@pytest.mark.asyncio
async def test_continue_assistant_message_uses_qualified_identifier_from_registry() -> None:
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" generated")
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.resolve_identifier_async.return_value = ModelIdentifier.parse("provider-a/model-a")
    registry.get.return_value = provider
    usecase = ContinueAssistantMessageUseCase(
        uow=uow,
        storage=AsyncMock(spec=MediaStorageInterface),
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )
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
            model_identifier=ModelIdentifier.parse("model-a"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )
    await consume(response.completion)

    registry.get.assert_called_once_with("provider-a")


def test_continue_request_accepts_missing_durable_target() -> None:
    request = ContinueAssistantMessageUseCaseRequest(
        session_id=uuid.uuid4(),
        source_message_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        target=None,
        chat_prompt_config=None,
    )

    assert request.target is None


@pytest.mark.asyncio
async def test_continue_rejects_request_options_for_unsupported_provider() -> None:
    provider = MagicMock(spec=LLMProviderInterface)
    usecase = make_usecase(StubUnitOfWork(), provider)
    request = ContinueAssistantMessageUseCaseRequest(
        session_id=uuid.uuid4(),
        source_message_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        provider_request_patch=ProviderRequestPatch(
            provider_request_options=ProviderRequestOptions.model_validate(
                {"chat_template_kwargs": {"target_lang": "en"}}
            )
        ),
        chat_prompt_config=None,
    )

    with pytest.raises(AppException) as error:
        await usecase.execute(request)

    assert error.value.error_code is ProviderErrorCode.REQUEST_OPTIONS_INVALID


def test_continue_request_rejects_durable_target_that_does_not_match_request() -> None:
    """The durable action target is a proof of the admitted operation, not caller metadata."""
    with pytest.raises(AppException, match="target does not match"):
        ContinueAssistantMessageUseCaseRequest(
            session_id=uuid.uuid4(),
            source_message_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            expected_revision=1,
            edited_content="accepted edit",
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            target=ContinueActionTarget(
                action_kind=DurableActionKind.CONTINUE,
                source_assistant_message_id=uuid.uuid4(),
                parent_message_id=None,
                assistant_message_id=uuid.uuid4(),
                delete_source=False,
                edited_content_digest="0" * 64,
            ),
            chat_prompt_config=None,
        )


@pytest.mark.asyncio
async def test_continue_assistant_message_raises_when_delete_source_fails_after_persist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed source delete reports a persistence error after trying to save the continuation."""
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assert source_assistant.id is not None
    remove_mock = AsyncMock(
        spec=uow.chat_message_command.remove_settled_session_message_graph,
        side_effect=AppException(ChatErrorCode.MESSAGE_DELETE_FAILED),
    )
    monkeypatch.setattr(
        uow.chat_message_command,
        "remove_settled_session_message_graph",
        remove_mock,
    )

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=1,
            delete_source_after_continue=True,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )

    with pytest.raises(AppException) as exc_info:
        await consume(response.completion)

    assert exc_info.value.error_code == ChatErrorCode.MESSAGE_DELETE_FAILED


@pytest.mark.asyncio
async def test_continue_assistant_message_rejects_images_when_model_lacks_vision() -> None:
    """Continuation validates source/history images against model capabilities before streaming."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    parent_user = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        text="Question",
        parent_id=None,
    )
    parent_user.parts.append(ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=uuid.uuid4()))
    source_assistant = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        text="Prefix",
        parent_id=parent_user.id,
    )
    await uow.chat_session_command.create_session(make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(session_id, parent_user)
    await uow.chat_message_command.add_session_message(session_id, source_assistant)
    assert source_assistant.id is not None

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(
            ContinueAssistantMessageUseCaseRequest(
                session_id=session_id,
                source_message_id=source_assistant.id,
                user_id=user_id,
                expected_revision=1,
                model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
                params=ChatParams(),
                assistant_message_id=uuid.uuid4(),
                capabilities=ModelCapabilities(image_input=CapabilitySupport.UNSUPPORTED),
                chat_prompt_config=None,
            )
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    provider.stream_chat_from_messages.assert_not_called()


@pytest.mark.asyncio
async def test_continue_assistant_message_resolves_image_media_before_provider_stream() -> None:
    """Image parts in continuation history are resolved before provider invocation."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    storage = AsyncMock(spec=MediaStorageInterface)
    storage.get.return_value = b"image-bytes"
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.resolve_async.return_value = provider
    usecase = ContinueAssistantMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    asset_id = uuid.uuid4()
    storage_key = MediaObjectKey.parse(f"media/{user_id}/{asset_id}/display.png")
    uow.media_asset.assets[asset_id] = MediaAsset.model_construct(
        owner_user_id=user_id,
        purpose=MediaPurpose.VISION,
        variants=[
            SimpleNamespace(
                kind=MediaVariantKind.ORIGINAL,
                storage_key=storage_key,
                content_type="image/png",
            )
        ],
    )
    parent_user = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        text="Question",
        parent_id=None,
    )
    parent_user.parts.append(ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=asset_id))
    source_assistant = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        text="Prefix",
        parent_id=parent_user.id,
    )
    await uow.chat_session_command.create_session(make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(session_id, parent_user)
    await uow.chat_message_command.add_session_message(session_id, source_assistant)
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            capabilities=ModelCapabilities(image_input=CapabilitySupport.SUPPORTED),
            chat_prompt_config=None,
        )
    )
    await consume(response.completion)

    provider_messages = provider.stream_chat_from_messages.call_args.kwargs["messages"]
    assert provider_messages[0].parts[-1] == ProviderImagePart(data=b"image-bytes", content_type="image/png")


@pytest.mark.asyncio
async def test_continue_assistant_message_does_not_emit_done_when_provider_omits_done() -> None:
    """Successful streams without a DONE frame still persist and emit metadata."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)

    def create_stream(*args: object, **kwargs: object) -> AsyncGenerator[ChatStreamEvent]:
        return stream_with_deltas(" suffix", include_done=False)

    provider.stream_chat_from_messages.side_effect = create_stream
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
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )
    chunks = await consume(response.completion)

    assert serialize_chat_stream_event(chunks[-1]).startswith("data: {")
    assert metadata_payloads(chunks)[-1]["persisted_message"]["continuation_source_message_id"] == str(
        source_assistant.id
    )


@pytest.mark.asyncio
async def test_continue_assistant_message_stream_error_without_done_returns_without_done() -> None:
    """Structured stream errors without DONE are forwarded after the persisted metadata."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)

    async def sse_stream(*args: object, **kwargs: object) -> AsyncGenerator[ChatStreamEvent]:
        yield event_from_sse_fixture('data: {"error":{"message":"provider failed"}}\n\n')

    provider.stream_chat_from_messages.side_effect = sse_stream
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
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )
    chunks = await consume(response.completion)

    assert [str(chunk.kind) for chunk in chunks] == ["metadata", "error"]
    assert isinstance(chunks[1], StreamErrorEvent)
    assert chunks[1].data.error.detail == "provider failed"


@pytest.mark.asyncio
async def test_continue_assistant_message_normalizes_provider_exception() -> None:
    """Unexpected provider exceptions pass through the continuation normalization path."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)

    async def sse_stream(*args: object, **kwargs: object) -> AsyncGenerator[ChatStreamEvent]:
        if _NEVER_YIELDS:
            yield event_from_sse_fixture("")
        raise RuntimeError("provider exploded")

    provider.stream_chat_from_messages.side_effect = sse_stream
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
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )

    with pytest.raises(RuntimeError, match="provider exploded"):
        await consume(response.completion)
