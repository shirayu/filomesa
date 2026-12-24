"""Apply saved-chat history policy and provider-only prompt templates."""

from __future__ import annotations

from datetime import UTC, datetime

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.chat_prompt_config import (
    ChatPromptConfig,
    ChatPromptTemplate,
    HistoryMessageSelection,
)
from filomesa.domain.value_objects.content_part import ContentPartType, DecisionInputPart, DecisionOutputPart, TextPart
from filomesa.domain.value_objects.content_part_operations import extract_display_text, extract_search_text
from filomesa.domain.value_objects.generation_record import GenerationContextSelection
from filomesa.domain.value_objects.identifiers import generate_message_id
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat.continuation_provider_messages import select_completed_user_assistant_pairs


def select_history_messages(
    messages: list[ChatMessage],
    config: ChatPromptConfig | None,
    *,
    preserve_trailing_user: bool = False,
) -> list[ChatMessage]:
    if config and config.history_message_selection == HistoryMessageSelection.COMPLETED_USER_ASSISTANT_PAIRS:
        return select_completed_user_assistant_pairs(messages, preserve_trailing_user=preserve_trailing_user)
    count = config.history_message_count if config else None
    if count is None:
        return messages
    return messages[-count:] if count else []


def apply_prompt_config(
    history_messages: list[ChatMessage],
    trailing_messages: list[ChatMessage],
    config: ChatPromptConfig | None,
    *,
    include_before_assistant: bool = True,
    preserve_trailing_user: bool = False,
) -> tuple[list[ChatMessage], GenerationContextSelection]:
    """Transform provider input while retaining the source messages for persistence.

    Interrupted answers without output leave before history selection, so they neither use up a history
    slot nor complete a user/assistant pair.
    """
    readable_history = [message for message in history_messages if not message.is_interrupted_without_output()]
    selected_history = select_history_messages(readable_history, config, preserve_trailing_user=preserve_trailing_user)
    selected_history = [
        message
        for message in selected_history
        if not any(isinstance(part, DecisionInputPart | DecisionOutputPart) for part in message.parts)
    ]
    template = config.manual_prompt_template if config else None
    transformed = [_wrap_message(message, template) for message in [*selected_history, *trailing_messages]]
    if template and template.before_system and not any(m.role == MessageRole.SYSTEM for m in transformed):
        transformed.insert(0, _synthetic_message(MessageRole.SYSTEM, template.before_system + template.after_system))
    if template and include_before_assistant and template.before_assistant:
        transformed.append(_synthetic_message(MessageRole.ASSISTANT, template.before_assistant))
    ids = [message.id for message in selected_history if message.id is not None]
    provenance = GenerationContextSelection(message_ids=ids, selected_message_count=len(selected_history))
    return transformed, provenance


def _wrap_message(message: ChatMessage, template: ChatPromptTemplate | None) -> ChatMessage:
    if template is None or message.role not in (MessageRole.SYSTEM, MessageRole.USER):
        return message
    before = template.before_system if message.role == MessageRole.SYSTEM else template.before_user
    after = template.after_system if message.role == MessageRole.SYSTEM else template.after_user
    if not before and not after:
        return message
    wrapped_content = f"{before}{extract_display_text(message.parts)}{after}"
    parts = [
        part.model_copy(update={"text": wrapped_content}) if isinstance(part, TextPart) else part
        for part in message.parts
    ]
    return message.model_copy(update={"parts": parts, "text_content": extract_search_text(parts)})


def _synthetic_message(role: MessageRole, text: str) -> ChatMessage:
    return ChatMessage(
        id=generate_message_id(),
        role=role,
        parts=[TextPart(type=ContentPartType.TEXT, text=text)],
        created_at=datetime.now(UTC),
    )
