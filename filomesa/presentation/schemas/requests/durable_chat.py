"""Request schemas for durable chat stream actions."""

from typing import Any

from pydantic import BaseModel, Field, TypeAdapter, model_validator

from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_prompt_config import ChatPromptConfig
from filomesa.domain.value_objects.durable_action_contract import (
    ContinueActionTarget,
    DurableActionTarget,
    EditSubmitActionTarget,
    RegenerateActionTarget,
    ResendActionTarget,
    SendActionTarget,
)
from filomesa.domain.value_objects.durable_action_target import edited_content_digest
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind
from filomesa.domain.value_objects.identifiers import MessageId, SessionRevision, WireModelId
from filomesa.domain.value_objects.model_metadata import ModelCapabilities
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.presentation.schemas.requests.chat import ProviderRequestPatch, SaveChatMessageRequest

_REQUEST_PAYLOAD_ADAPTER: TypeAdapter[dict[str, Any]] = TypeAdapter(dict[str, Any])


def _target_matches_message(target: DurableActionTarget, message: SaveChatMessageRequest) -> bool:
    if isinstance(target, SendActionTarget):
        return target.user_message_id == message.id and target.parent_message_id == message.parent_chat_message_id
    if isinstance(target, EditSubmitActionTarget):
        return (
            target.edited_user_message_id == message.id and target.parent_message_id == message.parent_chat_message_id
        )
    if isinstance(target, ResendActionTarget):
        return (
            target.resent_user_message_id == message.id and target.parent_message_id == message.parent_chat_message_id
        )
    if isinstance(target, RegenerateActionTarget):
        return target.parent_user_message_id == message.id
    return False


class SendChatMessageRequest(BaseModel):
    """Request schema for opening a durable chat action."""

    action_kind: DurableActionKind = Field(description="Durable stream-open operation discriminator")
    target: DurableActionTarget = Field(description="Action-kind-specific durable target binding")
    message: SaveChatMessageRequest = Field(description="The chat message to send")
    model: WireModelId = Field(description="Public model reference to use for generation")
    chat_prompt_config: ChatPromptConfig | None = Field(description="Effective saved-chat prompt configuration")
    params: ChatParams = Field(default_factory=ChatParams, description="Chat parameters")
    assistant_message_id: MessageId = Field(
        description="Client-generated assistant message ID that becomes the backend canonical ID."
    )
    expected_revision: SessionRevision = Field(
        description="Expected chat session revision before persisting the user message"
    )
    capabilities: ModelCapabilities = Field(
        default_factory=ModelCapabilities,
        description="Resolved model capability contract used for send-time validation",
    )
    provider_request_options: ProviderRequestOptions | None = Field(default=None, exclude=True)

    @model_validator(mode="before")
    @classmethod
    def reject_removed_provider_field(cls, data: object) -> dict[str, Any]:
        if not isinstance(data, dict):
            return {}
        if "provider" in data:
            raise ValueError("The provider field is not supported; qualify model instead")
        if "context_selection" in data:
            raise ValueError("context_selection is backend-derived and cannot be supplied by the client")
        return _REQUEST_PAYLOAD_ADAPTER.validate_python(data)

    @model_validator(mode="after")
    def validate_target_binding(self) -> SendChatMessageRequest:
        if self.action_kind == DurableActionKind.CONTINUE:
            raise ValueError("continue uses the dedicated continuation endpoint")
        if self.target.action_kind != self.action_kind:
            raise ValueError("action_kind must match target.action_kind")
        if self.target.assistant_message_id != self.assistant_message_id:
            raise ValueError("target assistant_message_id must match request assistant_message_id")
        if not _target_matches_message(self.target, self.message):
            raise ValueError("target message identity must match request message identity")
        return self


class ContinueAssistantMessageRequest(BaseModel):
    """Request schema for continuing an existing persisted assistant message."""

    target: ContinueActionTarget = Field(
        description="Exact durable continuation target binding",
    )
    assistant_message_id: MessageId = Field(
        description="Client-generated assistant message ID that becomes the backend canonical ID."
    )
    expected_revision: SessionRevision = Field(
        description="Expected chat session revision before persisting the continuation"
    )
    edited_content: str | None = Field(
        default=None,
        description="Assistant prefix to continue from. When null, the source message content is used.",
    )
    delete_source_after_continue: bool = Field(
        default=False,
        description="Delete the source branch after the continuation is successfully persisted.",
    )
    model: WireModelId = Field(description="Public model reference to use for generation")
    chat_prompt_config: ChatPromptConfig | None = Field(description="Effective saved-chat prompt configuration")
    params: ChatParams = Field(default_factory=ChatParams, description="Chat parameters")
    capabilities: ModelCapabilities = Field(
        default_factory=ModelCapabilities,
        description="Resolved model capability contract used for continuation-time validation",
    )
    provider_request_patch: ProviderRequestPatch | None = Field(
        default=None,
        description="Provider-only workflow patch. This never becomes the DB persistence command.",
    )

    @model_validator(mode="before")
    @classmethod
    def reject_removed_provider_field(cls, data: object) -> dict[str, Any]:
        if not isinstance(data, dict):
            return {}
        if "provider" in data:
            raise ValueError("The provider field is not supported; qualify model instead")
        if "context_selection" in data:
            raise ValueError("context_selection is backend-derived and cannot be supplied by the client")
        return _REQUEST_PAYLOAD_ADAPTER.validate_python(data)

    @model_validator(mode="after")
    def validate_target_binding(self) -> ContinueAssistantMessageRequest:
        if self.target.assistant_message_id != self.assistant_message_id:
            raise ValueError("target assistant_message_id must match request assistant_message_id")
        if self.target.delete_source != self.delete_source_after_continue:
            raise ValueError("target delete_source must match delete_source_after_continue")
        if self.target.edited_content_digest != edited_content_digest(self.edited_content):
            raise ValueError("target edited_content_digest must match edited_content")
        return self
