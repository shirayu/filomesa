"""Decision messages never reach the provider; ordinary chat around them is unchanged."""

import json
from pathlib import Path
from typing import Any

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part_operations import parse_content_part
from filomesa.domain.value_objects.identifiers import generate_user_id
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.providers.openai_payload_builder import prepare_openai_api_messages
from filomesa.usecase.chat.provider_message_conversion import build_provider_message, build_provider_messages

_EXAMPLES: list[dict[str, Any]] = json.loads(
    (Path(__file__).resolve().parents[3] / "fixtures" / "decision_summary" / "examples.json").read_text("utf-8")
)


class _NoopUnitOfWork:
    """build_provider_messages only opens the unit of work; no media is resolved for text-only history."""

    async def __aenter__(self) -> _NoopUnitOfWork:
        return self

    async def __aexit__(self, *_exc: object) -> None:
        return None


def _text(role: MessageRole, text: str) -> ChatMessage:
    return ChatMessage(role=role, parts=[parse_content_part({"type": "text", "text": text})])


@pytest.mark.asyncio
@pytest.mark.parametrize("example", _EXAMPLES, ids=[example["name"] for example in _EXAMPLES])
async def test_decision_parts_are_rejected_by_the_single_message_conversion(example: dict[str, Any]) -> None:
    for role, key in ((MessageRole.USER, "input"), (MessageRole.ASSISTANT, "output")):
        message = ChatMessage(role=role, parts=[parse_content_part(example[key])])
        with pytest.raises(AppException):
            await build_provider_message(
                role=message.role, text_content=message.text_content, parts=message.parts, resolver=None
            )


@pytest.mark.asyncio
@pytest.mark.parametrize("example", _EXAMPLES, ids=[example["name"] for example in _EXAMPLES])
async def test_history_keeps_ordinary_chat_and_drops_whole_decision_messages(example: dict[str, Any]) -> None:
    history = [
        _text(MessageRole.USER, "Hello"),
        _text(MessageRole.ASSISTANT, "Hi"),
        ChatMessage(role=MessageRole.USER, parts=[parse_content_part(example["input"])]),
        ChatMessage(role=MessageRole.ASSISTANT, parts=[parse_content_part(example["output"])]),
        _text(MessageRole.USER, "Why did it pick that?"),
    ]

    provider_messages = await build_provider_messages(
        _NoopUnitOfWork(),  # pyright: ignore[reportArgumentType]  # minimal async-context stub
        object(),  # pyright: ignore[reportArgumentType]  # storage is untouched without media
        history,
        generate_user_id(),
    )

    assert prepare_openai_api_messages(provider_messages) == [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi"},
        {"role": "user", "content": "Why did it pick that?"},
    ]


@pytest.mark.asyncio
async def test_decision_message_attachments_are_dropped_before_media_resolution() -> None:
    example = _EXAMPLES[0]
    image = parse_content_part(
        {"type": "image", "media_asset_id": "00000000-0000-4000-8000-000000000001", "media_type": "image/png"}
    )
    history = [
        ChatMessage(role=MessageRole.USER, parts=[image, parse_content_part(example["input"])]),
        _text(MessageRole.USER, "Next"),
    ]

    provider_messages = await build_provider_messages(
        _NoopUnitOfWork(),  # pyright: ignore[reportArgumentType]  # minimal async-context stub
        object(),  # pyright: ignore[reportArgumentType]  # an image resolution would fail on this stub
        history,
        generate_user_id(),
    )

    assert prepare_openai_api_messages(provider_messages) == [{"role": "user", "content": "Next"}]
