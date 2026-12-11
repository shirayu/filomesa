"""SDK transport tests for typed sampling parameters."""

from __future__ import annotations

import json

import httpx2 as httpx
import pytest
from openai import AsyncOpenAI

from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.infrastructure.providers.openai_compatible import OpenAICompatibleProvider


def _messages() -> list[ProviderMessage]:
    return [ProviderMessage(role=MessageRole.USER, text_content="Hello")]


@pytest.mark.parametrize(
    ("provider_type", "repetition_key"),
    [
        (ProviderType.OPENAI_COMPATIBLE, "repetition_penalty"),
        (ProviderType.LLAMA_SWAP, "repeat_penalty"),
        (ProviderType.LLAMA_CPP, "repeat_penalty"),
    ],
)
@pytest.mark.asyncio
async def test_provider_request_options_reach_http_body_without_sdk_wrapper(
    provider_type: ProviderType, repetition_key: str
) -> None:
    bodies: list[dict[str, object]] = []

    async def handle(request: httpx.Request) -> httpx.Response:

        bodies.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-test",
                "object": "chat.completion",
                "created": 0,
                "model": "model-a-translate",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": "ok"},
                    }
                ],
            },
        )

    client = AsyncOpenAI(
        api_key="test-key",
        base_url="http://provider.test/v1",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle)),
    )
    provider = OpenAICompatibleProvider(client, storage=None, provider_type=provider_type)
    options = ["en", "ja"]
    for target in options:
        await provider.complete_chat(
            ChatCompletionRequest(
                messages=_messages(),
                model="model-a-translate",
                stream=False,
                top_k=0,
                repetition_penalty=1.05,
                provider_request_options=ProviderRequestOptions.model_validate(
                    {"chat_template_kwargs": {"target_lang": target}}
                ),
            )
        )

    assert [body["top_k"] for body in bodies] == [0, 0]
    assert [body[repetition_key] for body in bodies] == [1.05, 1.05]
    other_key = "repeat_penalty" if repetition_key == "repetition_penalty" else "repetition_penalty"
    assert all(other_key not in body for body in bodies)
    assert [body["chat_template_kwargs"] for body in bodies] == [
        {"target_lang": "en"},
        {"target_lang": "ja"},
    ]
    assert all("extra_body" not in body for body in bodies)
    await client.close()


@pytest.mark.parametrize("provider_type", list(ProviderType))
@pytest.mark.asyncio
async def test_streaming_sampling_values_reach_http_body_for_each_provider_type(provider_type: ProviderType) -> None:
    bodies: list[dict[str, object]] = []

    async def handle(request: httpx.Request) -> httpx.Response:

        body = json.loads(request.content)
        bodies.append(body)
        chunk = {
            "id": "chatcmpl-stream-test",
            "object": "chat.completion.chunk",
            "created": 0,
            "model": "model-a-translate",
            "choices": [{"index": 0, "delta": {"content": "ok"}, "finish_reason": None}],
        }
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n",
        )

    client = AsyncOpenAI(
        api_key="test-key",
        base_url="http://provider.test/v1",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle)),
    )
    provider = OpenAICompatibleProvider(client, storage=None, provider_type=provider_type)
    events = [
        event
        async for event in provider.stream_chat_with_request_options(
            _messages(),
            "model-a-translate",
            ChatParams(top_k=0, repetition_penalty=1.05),
            None,
        )
    ]

    assert events
    assert bodies[0]["top_k"] == 0
    expected_key = "repetition_penalty" if provider_type is ProviderType.OPENAI_COMPATIBLE else "repeat_penalty"
    other_key = "repeat_penalty" if expected_key == "repetition_penalty" else "repetition_penalty"
    assert bodies[0][expected_key] == 1.05
    assert other_key not in bodies[0]
    await client.close()
