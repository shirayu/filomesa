"""Send use case request contract coverage for durable action targets."""

import uuid
from typing import Any

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.durable_action_contract import (
    EditSubmitActionTarget,
    RegenerateActionTarget,
    SendActionTarget,
)
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind
from filomesa.domain.value_objects.identifiers import MessageId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_metadata import CapabilitySupport, ModelCapabilities
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCaseRequest
from tests.factories import validate_message_id


def _message(*, message_id: MessageId | None = None, parent_id: MessageId | None = None) -> ChatMessage:
    return ChatMessage(
        id=message_id if message_id is not None else uuid.uuid4(),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="hello")],
        parent_chat_message_id=parent_id,
    )


def _target(
    *,
    kind: DurableActionKind = DurableActionKind.SEND,
    message_id: MessageId,
    parent_id: MessageId | None,
    assistant_message_id: MessageId,
) -> SendActionTarget | EditSubmitActionTarget | RegenerateActionTarget:
    if kind is DurableActionKind.EDIT_SUBMIT:
        return EditSubmitActionTarget(
            action_kind=kind,
            source_user_message_id=uuid.uuid4(),
            edited_user_message_id=message_id,
            parent_message_id=parent_id,
            assistant_message_id=assistant_message_id,
        )
    if kind is DurableActionKind.REGENERATE:
        return RegenerateActionTarget(
            action_kind=kind,
            source_assistant_message_id=uuid.uuid4(),
            parent_user_message_id=message_id,
            assistant_message_id=assistant_message_id,
        )
    return SendActionTarget(
        action_kind=kind,
        user_message_id=message_id,
        parent_message_id=parent_id,
        assistant_message_id=assistant_message_id,
    )


def _request(**overrides: Any) -> SendChatMessageUseCaseRequest:
    message = overrides.pop("message", _message())
    assistant_message_id = overrides.pop("assistant_message_id", uuid.uuid4())
    target = overrides.pop(
        "target",
        _target(
            message_id=validate_message_id(message.id),
            parent_id=message.parent_chat_message_id,
            assistant_message_id=assistant_message_id,
        ),
    )
    action_kind = overrides.pop("action_kind", target.action_kind if target is not None else DurableActionKind.SEND)
    action_id = overrides.pop("action_id", uuid.uuid4())
    request_correlation_id = overrides.pop("request_correlation_id", uuid.uuid4())
    return SendChatMessageUseCaseRequest(
        session_id=uuid.uuid4(),
        message=message,
        user_id=uuid.uuid4(),
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=assistant_message_id,
        expected_revision=1,
        action_kind=action_kind,
        action_id=action_id,
        request_correlation_id=request_correlation_id,
        target=target,
        **overrides,
        chat_prompt_config=None,
    )


def test_send_durable_request_accepts_matching_target_identity() -> None:
    request = _request()

    assert request.target is not None


def test_reasoning_capability_is_accepted_without_changing_durable_request_identity() -> None:
    baseline = _request()
    reasoning_request = baseline.model_copy(
        update={"capabilities": ModelCapabilities(reasoning=CapabilitySupport.SUPPORTED)}
    )

    assert reasoning_request.capabilities.reasoning is CapabilitySupport.SUPPORTED
    assert reasoning_request.model_dump(exclude={"capabilities"}) == baseline.model_dump(exclude={"capabilities"})


@pytest.mark.parametrize(
    "overrides",
    (
        {"request_correlation_id": None},
        {"action_id": None},
        {"target": None},
    ),
)
def test_send_durable_request_rejects_partial_durable_fields(overrides: dict[str, object]) -> None:
    with pytest.raises(AppException, match="provided together"):
        _request(**overrides)


def test_send_durable_request_rejects_action_kind_mismatch() -> None:
    message = _message()
    assistant_message_id: MessageId = uuid.uuid4()
    target = _target(
        kind=DurableActionKind.EDIT_SUBMIT,
        message_id=validate_message_id(message.id),
        parent_id=message.parent_chat_message_id,
        assistant_message_id=assistant_message_id,
    )

    with pytest.raises(AppException, match="does not match"):
        _request(
            message=message,
            assistant_message_id=assistant_message_id,
            action_kind=DurableActionKind.SEND,
            target=target,
        )


def test_send_durable_request_rejects_assistant_identity_mismatch() -> None:
    message = _message()
    target = _target(
        message_id=validate_message_id(message.id),
        parent_id=message.parent_chat_message_id,
        assistant_message_id=uuid.uuid4(),
    )

    with pytest.raises(AppException, match="does not match"):
        _request(message=message, assistant_message_id=uuid.uuid4(), target=target)


def test_send_durable_request_rejects_message_identity_mismatch() -> None:
    message = _message()
    target = _target(
        message_id=uuid.uuid4(),
        parent_id=message.parent_chat_message_id,
        assistant_message_id=uuid.uuid4(),
    )

    with pytest.raises(AppException, match="does not match"):
        _request(message=message, assistant_message_id=target.assistant_message_id, target=target)


def test_send_durable_request_rejects_parent_identity_mismatch() -> None:
    message = _message(parent_id=uuid.uuid4())
    target = _target(
        message_id=validate_message_id(message.id),
        parent_id=uuid.uuid4(),
        assistant_message_id=uuid.uuid4(),
    )

    with pytest.raises(AppException, match="does not match"):
        _request(message=message, assistant_message_id=target.assistant_message_id, target=target)


def test_send_durable_request_rejects_continue_target() -> None:
    message = _message()
    target = SendActionTarget(
        action_kind=DurableActionKind.SEND,
        user_message_id=validate_message_id(message.id),
        parent_message_id=message.parent_chat_message_id,
        assistant_message_id=uuid.uuid4(),
    )

    with pytest.raises(AppException, match="does not match"):
        _request(action_kind=DurableActionKind.CONTINUE, target=target)
