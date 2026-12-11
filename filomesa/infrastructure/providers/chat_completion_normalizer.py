"""Normalize provider-specific content envelopes in chat completions."""

from openai.types.chat import ChatCompletion
from openai.types.chat.chat_completion import Choice

from filomesa.domain.services.provider_content import split_provider_content_parts
from filomesa.infrastructure.providers.reasoning_envelope import normalize_reasoning_envelope


def normalize_chat_completion(completion: ChatCompletion) -> ChatCompletion:
    """Separate content-level reasoning from answer text in provider output."""
    normalized_choices: list[Choice] = []
    changed = False

    for choice in completion.choices:
        message = choice.message
        normalize_reasoning_envelope(message)
        content = message.content
        if not isinstance(content, str):
            normalized_choices.append(choice)
            continue

        parts = split_provider_content_parts(content)
        message_updates: dict[str, object] = {}
        if parts.answer != content:
            message_updates["content"] = parts.answer
        if parts.reasoning:
            existing_reasoning = getattr(message, "reasoning_content", None)
            message_updates["reasoning_content"] = (
                f"{existing_reasoning}{parts.reasoning}" if isinstance(existing_reasoning, str) else parts.reasoning
            )

        if not message_updates:
            normalized_choices.append(choice)
            continue

        changed = True
        normalized_message = message.model_copy(update=message_updates)
        normalized_choices.append(choice.model_copy(update={"message": normalized_message}))

    return completion.model_copy(update={"choices": normalized_choices}) if changed else completion
