"""OpenAI-compatible chat payload construction from provider-bound message parts."""

import base64
from typing import Any

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import ReasoningPart, TextAttachmentPart, TextPart
from filomesa.domain.value_objects.media_constraints import audio_provider_format
from filomesa.domain.value_objects.provider_message import (
    ProviderAudioPart,
    ProviderImagePart,
    ProviderMessage,
    ProviderMessagePart,
)

# Parts that are never provider-sendable on the request path: they are explicitly
# excluded (not silently skipped) because they are response-only or not part of
# the accepted persisted/patch vocabulary. See docs/backend/architecture/providers.md
# for the request-capable vs response-only contract this mirrors.
_REQUEST_EXCLUDED_PART_TYPES = (ReasoningPart,)


def _convert_media_part(part: ProviderImagePart | ProviderAudioPart) -> dict[str, Any]:
    base64_str = base64.b64encode(part.data).decode("utf-8")
    if isinstance(part, ProviderImagePart):
        return {"type": "image_url", "image_url": {"url": f"data:{part.content_type};base64,{base64_str}"}}
    return {
        "type": "input_audio",
        "input_audio": {"data": base64_str, "format": audio_provider_format(part.content_type)},
    }


def _convert_message_part(part: ProviderMessagePart) -> tuple[dict[str, Any], bool] | None:
    """Convert one provider part to a wire content dict and its "has sendable content" flag.

    Returns None when the part is explicitly excluded by policy (not sent, not an error).
    Raises AppException for any part type outside the accepted/excluded vocabulary.
    """
    if isinstance(part, TextPart):
        return {"type": "text", "text": part.text}, bool(part.text.strip())
    if isinstance(part, TextAttachmentPart):
        return {"type": "text", "text": f"{part.filename}:\n{part.text}"}, True
    if isinstance(part, ProviderImagePart | ProviderAudioPart):
        return _convert_media_part(part), True
    if isinstance(part, _REQUEST_EXCLUDED_PART_TYPES):
        return None
    raise AppException(
        ValidationErrorCode.FIELD_INVALID,
        f"Content part type {type(part).__name__} is not provider-sendable",
    )


def _prepare_message_payload(msg: ProviderMessage) -> dict[str, Any]:
    content_parts: list[dict[str, Any]] = []
    has_media = False
    has_sendable_content = False
    for part in msg.parts:
        converted = _convert_message_part(part)
        if converted is None:
            continue
        content_dict, is_sendable = converted
        content_parts.append(content_dict)
        has_sendable_content = has_sendable_content or is_sendable
        has_media = has_media or isinstance(part, ProviderImagePart | ProviderAudioPart)

    if not has_sendable_content:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            "Message has no provider-sendable content after excluding response-only parts",
        )

    if has_media:
        return {"role": msg.role.value, "content": content_parts}
    return {"role": msg.role.value, "content": msg.text_content}


def prepare_openai_api_messages(messages: list[ProviderMessage]) -> list[dict[str, Any]]:
    """Prepare chat completion message payloads for OpenAI-compatible providers.

    Every ContentPart on a message is either sent (text/text_attachment/image/
    audio), explicitly excluded by policy (assistant reasoning, which is never
    replayed to the provider as request content), or rejected as unsupported.
    A message that ends up with no provider-sendable content after explicit
    exclusion is rejected rather than sent as an empty or text-only payload.
    """
    return [_prepare_message_payload(msg) for msg in messages]
