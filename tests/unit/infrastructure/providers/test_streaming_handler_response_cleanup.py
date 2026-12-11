"""StreamingChatHandler outer response_stream.aclose() cleanup contract.

Split out of test_streaming_handler_errors.py to stay under the backend-test
line-count budget. Covers stream_chat's own finally block -- distinct from
the already-tested close_provider_stream failure paths in
test_streaming_handler_errors.py and test_stream_cleanup.py, which are
swallowed one layer down inside _stream_response's own finally.
"""

from __future__ import annotations

from typing import Any

import pytest

from filomesa.domain.value_objects.chat_request import ChatStreamRequest
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.infrastructure.providers.streaming_handler import StreamingChatHandler
from filomesa.presentation.streaming import serialize_chat_stream_event
from tests.unit.infrastructure.providers.streaming_handler_test_helpers import build_api_payload


class RaisingAcloseGenerator:
    def __aiter__(self) -> RaisingAcloseGenerator:
        return self

    async def __anext__(self) -> str:
        raise StopAsyncIteration

    async def aclose(self) -> None:
        raise RuntimeError("outer response_stream aclose failed")


@pytest.fixture
def sample_request() -> ChatStreamRequest:
    return ChatStreamRequest(
        model="gpt-error",
        messages=[ProviderMessage(role=MessageRole.USER, text_content="test")],
    )


@pytest.fixture
def sample_payload(sample_request: ChatStreamRequest) -> dict[str, Any]:
    return build_api_payload(sample_request)


@pytest.mark.asyncio
async def test_stream_chat_logs_warning_when_response_stream_aclose_raises_after_success(
    streaming_handler: StreamingChatHandler,
    sample_request: ChatStreamRequest,
    sample_payload: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def fake_stream_response(self: StreamingChatHandler, **_kwargs: object) -> RaisingAcloseGenerator:
        return RaisingAcloseGenerator()

    monkeypatch.setattr(StreamingChatHandler, "_stream_response", fake_stream_response)

    with caplog.at_level("WARNING"):
        chunks = [
            serialize_chat_stream_event(chunk)
            async for chunk in streaming_handler.stream_chat(sample_request, sample_payload)
        ]

    assert chunks == ["data: [DONE]\n\n"]
    assert "Streaming response cleanup failed" in caplog.text
