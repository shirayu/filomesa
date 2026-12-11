"""Provider-message construction helpers for assistant continuation."""

from __future__ import annotations

from datetime import UTC, datetime

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.identifiers import MessageId, generate_message_id
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_request_patch_mode import ProviderRequestPatchMode
from filomesa.usecase.chat.continue_assistant_message_contract import (
    ContinueAssistantMessageUseCaseRequest,
    ProviderRequestPatch,
)


def build_ordered_history(history: list[ChatMessage], leaf_message_id: MessageId | None) -> list[ChatMessage]:
    """Build a root-to-leaf chain ending at leaf_message_id."""
    if leaf_message_id is None:
        return []
    msg_map = {msg.id: msg for msg in history if msg.id is not None}
    ordered_history: list[ChatMessage] = []
    cursor: MessageId | None = leaf_message_id
    while cursor is not None:
        current_message = msg_map.get(cursor)
        if current_message is None:
            break
        ordered_history.append(current_message)
        cursor = current_message.parent_chat_message_id
    ordered_history.reverse()
    return ordered_history


def select_completed_user_assistant_pairs(
    messages: list[ChatMessage],
    *,
    preserve_trailing_user: bool = False,
) -> list[ChatMessage]:
    """Keep complete user/assistant pairs, optionally retaining a final continuation source user."""
    selected: list[ChatMessage] = []
    index = 0
    while index + 1 < len(messages):
        current = messages[index]
        following = messages[index + 1]
        if current.role == MessageRole.USER and following.role == MessageRole.ASSISTANT:
            selected.extend((current, following))
            index += 2
        else:
            index += 1
    if preserve_trailing_user and index == len(messages) - 1 and messages[index].role == MessageRole.USER:
        selected.append(messages[index])
    return selected


def build_prefix_message(
    source_message: ChatMessage,
    request: ContinueAssistantMessageUseCaseRequest,
) -> ChatMessage:
    """Build provider-only assistant prefix message."""
    prefix_text = request.edited_content if request.edited_content is not None else source_message.text_content
    return ChatMessage(
        id=generate_message_id(),
        role=MessageRole.ASSISTANT,
        parts=[TextPart(type=ContentPartType.TEXT, text=prefix_text)],
        session_id=request.session_id,
        user_id=request.user_id,
        parent_chat_message_id=source_message.parent_chat_message_id,
        created_at=datetime.now(UTC),
    )


def apply_provider_request_patch(
    *,
    constructed_messages: list[ChatMessage],
    patch: ProviderRequestPatch | None,
) -> list[ChatMessage]:
    """Apply provider-only workflow request message patch."""
    if patch is None or not patch.request_messages:
        return constructed_messages
    patch_messages = [
        ChatMessage(
            id=generate_message_id(),
            role=message.role,
            parts=message.parts,
            created_at=datetime.now(UTC),
        )
        for message in patch.request_messages
    ]
    if patch.request_messages_mode == ProviderRequestPatchMode.REPLACE:
        return patch_messages
    return [*constructed_messages, *patch_messages]
