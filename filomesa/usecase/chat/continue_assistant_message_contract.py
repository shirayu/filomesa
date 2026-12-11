"""Contracts for assistant continuation use case."""

from __future__ import annotations

from collections.abc import AsyncGenerator

from pydantic import Field, model_validator

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_prompt_config import ChatPromptConfig
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.content_part import ContentPart
from filomesa.domain.value_objects.durable_action_contract import ContinueActionTarget
from filomesa.domain.value_objects.durable_action_target import edited_content_digest
from filomesa.domain.value_objects.identifiers import (
    ActionId,
    MessageId,
    RequestCorrelationId,
    SessionId,
    SessionRevision,
    UserId,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_metadata import ModelCapabilities
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.domain.value_objects.provider_request_patch_mode import ProviderRequestPatchMode
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class ProviderRequestPatchMessage(UseCaseRequest):
    """Provider-only request message override. This is not persisted."""

    role: MessageRole
    parts: list[ContentPart]


class ProviderRequestPatch(UseCaseRequest):
    """Provider-only workflow patch for continuation request construction."""

    params: ChatParams | None = None
    provider_request_options: ProviderRequestOptions | None = None
    request_messages: list[ProviderRequestPatchMessage] | None = None
    request_messages_mode: ProviderRequestPatchMode = ProviderRequestPatchMode.APPEND


class ContinueAssistantMessageUseCaseRequest(UseCaseRequest):
    """Request for continuing an existing assistant message in a persisted session."""

    session_id: SessionId
    source_message_id: MessageId
    assistant_message_id: MessageId
    user_id: UserId
    edited_content: str | None = None
    delete_source_after_continue: bool = False
    model_identifier: ModelIdentifier
    params: ChatParams
    expected_revision: SessionRevision
    capabilities: ModelCapabilities = Field(default_factory=ModelCapabilities)
    provider_request_patch: ProviderRequestPatch | None = None
    chat_prompt_config: ChatPromptConfig | None
    action_id: ActionId | None = None
    request_correlation_id: RequestCorrelationId | None = None
    target: ContinueActionTarget | None = None

    @model_validator(mode="after")
    def validate_durable_target(self) -> ContinueAssistantMessageUseCaseRequest:
        if self.target is None:
            return self
        if (
            self.target.source_assistant_message_id != self.source_message_id
            or self.target.assistant_message_id != self.assistant_message_id
            or self.target.delete_source != self.delete_source_after_continue
            or self.target.edited_content_digest != edited_content_digest(self.edited_content)
        ):
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                "Continuation durable target does not match the request",
            )
        return self


class ContinueAssistantMessageUseCaseResponse(UseCaseResponse):
    """Response for assistant continuation containing response stream."""

    completion: AsyncGenerator[ChatStreamEvent]
