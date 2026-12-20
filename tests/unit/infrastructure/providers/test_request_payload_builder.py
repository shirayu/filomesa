"""Tests for RequestPayloadBuilder payload generation."""

import json
from pathlib import Path
from unittest.mock import MagicMock

from pytest import MonkeyPatch

from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_request import (
    ChatCompletionRequest,
    ChatStreamRequest,
    StreamOptions,
)
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderImagePart, ProviderMessage
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.domain.value_objects.reasoning_effort import ReasoningEffort
from filomesa.infrastructure.providers.request_builder import RequestPayloadBuilder


def _base_messages() -> list[ProviderMessage]:
    return [ProviderMessage(role=MessageRole.USER, text_content="Hello")]


def test_build_api_payload_generates_seed_when_missing(monkeypatch: MonkeyPatch) -> None:
    request = ChatCompletionRequest(
        messages=_base_messages(),
        model="gpt-test",
        stream=False,
        chat_params=ChatParams(seed=None),
    )

    def _fake_randint(start: int, stop: int) -> int:
        return 987654321

    monkeypatch.setattr(
        "filomesa.infrastructure.providers.request_builder.random.randint",
        _fake_randint,
    )

    payload = RequestPayloadBuilder.build_api_payload(request)

    assert payload["seed"] == 987654321
    assert request.chat_params is not None and request.chat_params.seed is None


def test_build_api_payload_includes_stream_options() -> None:
    stream_request = ChatStreamRequest(
        messages=_base_messages(),
        model="gpt-stream",
        stream_options=StreamOptions(include_usage=False),
        options={"response_format": "json_object"},
    )

    payload = RequestPayloadBuilder.build_api_payload(stream_request)

    assert payload["stream"] is True
    assert payload["stream_options"] == {"include_usage": False}
    assert payload["response_format"] == "json_object"


def test_build_api_payload_uses_existing_seed(monkeypatch: MonkeyPatch) -> None:
    request = ChatCompletionRequest(
        messages=_base_messages(),
        model="gpt-seeded",
        stream=False,
        chat_params=ChatParams(seed=4242),
    )

    randint_mock = MagicMock(return_value=999)
    monkeypatch.setattr(
        "filomesa.infrastructure.providers.request_builder.random.randint",
        randint_mock,
    )

    payload = RequestPayloadBuilder.build_api_payload(request)

    assert payload["seed"] == 4242
    randint_mock.assert_not_called()


def test_build_api_payload_uses_chat_params_reasoning_effort_once() -> None:
    request = ChatCompletionRequest(
        messages=_base_messages(),
        model="reasoning-model",
        chat_params=ChatParams(reasoning_effort=ReasoningEffort.HIGH),
        options={"reasoning_effort": "low", "custom_flag": True},
    )

    payload = RequestPayloadBuilder.build_api_payload(request)

    assert payload["reasoning_effort"] == "high"
    assert payload["custom_flag"] is True


def test_build_api_payload_omits_unset_reasoning_effort() -> None:
    payload = RequestPayloadBuilder.build_api_payload(
        ChatCompletionRequest(messages=_base_messages(), model="plain-model", chat_params=ChatParams())
    )

    assert "reasoning_effort" not in payload


def test_build_api_payload_includes_optional_fields() -> None:
    request = ChatCompletionRequest(
        messages=[
            ProviderMessage(role=MessageRole.SYSTEM, text_content="Guidance"),
            ProviderMessage(role=MessageRole.USER, text_content="Tell me a joke"),
        ],
        model="gpt-extended",
        stream=True,
        temperature=0.7,
        max_tokens=256,
        top_p=0.85,
        top_k=40,
        frequency_penalty=0.4,
        presence_penalty=-0.2,
        stop=["END"],
        options={"response_format": {"type": "json_object"}, "custom_flag": True},
    )

    payload = RequestPayloadBuilder.build_api_payload(request)

    assert payload["temperature"] == 0.7
    assert payload["max_tokens"] == 256
    assert payload["top_p"] == 0.85
    assert payload["extra_body"]["top_k"] == 40
    assert payload["frequency_penalty"] == 0.4
    assert payload["presence_penalty"] == -0.2
    assert payload["stop"] == ["END"]
    assert payload["stream"] is True
    assert payload["response_format"] == {"type": "json_object"}
    assert payload["custom_flag"] is True
    assert payload["messages"][0] == {"role": "system", "content": "Guidance"}


def test_build_api_payload_includes_image_content_for_sessionless_completion() -> None:
    """Regression: a sessionless non-streaming request with an image must not be sent as text-only."""
    message = ProviderMessage(
        role=MessageRole.USER,
        parts=[
            TextPart(type=ContentPartType.TEXT, text="look at this"),
            ProviderImagePart(data=b"raw-image-bytes", content_type="image/png"),
        ],
    )
    request = ChatCompletionRequest(messages=[message], model="gpt-4", stream=False)

    payload = RequestPayloadBuilder.build_api_payload(request)

    assert payload["messages"][0]["content"] == [
        {"type": "text", "text": "look at this"},
        {
            "type": "image_url",
            "image_url": {"url": "data:image/png;base64,cmF3LWltYWdlLWJ5dGVz"},
        },
    ]


def test_build_api_payload_keeps_sdk_wrapper_outside_application_options() -> None:
    request = ChatCompletionRequest(
        messages=_base_messages(),
        model="model-a-translate",
        provider_request_options=ProviderRequestOptions.model_validate(
            {
                "chat_template_kwargs": {
                    "target_lang": "en",
                    "form": "default",
                    "glossary": [{"source": "admin panel", "target": "dashboard"}],
                }
            }
        ),
    )

    payload = RequestPayloadBuilder.build_api_payload(request)

    assert payload["extra_body"] == {
        "chat_template_kwargs": {
            "target_lang": "en",
            "form": "default",
            "glossary": [{"source": "admin panel", "target": "dashboard"}],
        }
    }


def test_build_api_payload_omits_empty_provider_template_options() -> None:
    request = ChatCompletionRequest(
        messages=_base_messages(),
        model="plain-model",
        provider_request_options=ProviderRequestOptions.model_validate({"chat_template_kwargs": {}}),
    )

    payload = RequestPayloadBuilder.build_api_payload(request)

    assert "extra_body" not in payload


def test_plamo_translation_options_match_the_frozen_model_card_fixture() -> None:
    fixture_path = (
        Path(__file__).resolve().parents[4]
        / "examples/workflow/before_stream_start/_tests/plamo-3-translate-model-card.fixture"
    )
    fixture = json.loads(fixture_path.read_text())
    request = ChatCompletionRequest(
        messages=_base_messages(),
        model="plamo-3-translate-31b",
        provider_request_options=ProviderRequestOptions.model_validate(
            {
                "chat_template_kwargs": {
                    "target_lang": "ja",
                    "source_lang": "",
                    "form": "",
                    "context": "",
                    "glossary": [
                        {"source": "dashboard", "target": "dashboard"},
                        {"source": "project", "target": "project"},
                    ],
                }
            }
        ),
    )

    payload = RequestPayloadBuilder.build_api_payload(request)

    assert payload["extra_body"]["chat_template_kwargs"] == fixture["expected_chat_template_kwargs"]


def test_sampling_values_use_provider_wire_keys_and_merge_extra_body() -> None:
    request = ChatCompletionRequest(
        messages=_base_messages(),
        model="sampling-model",
        top_k=0,
        repetition_penalty=1.05,
        provider_request_options=ProviderRequestOptions.model_validate(
            {"chat_template_kwargs": {"enable_thinking": False}}
        ),
    )

    expected = {
        ProviderType.OPENAI_COMPATIBLE: {"top_k": 0, "repetition_penalty": 1.05},
        ProviderType.LLAMA_SWAP: {"top_k": 0, "repeat_penalty": 1.05},
        ProviderType.LLAMA_CPP: {"top_k": 0, "repeat_penalty": 1.05},
    }
    assert set(RequestPayloadBuilder.REPETITION_PENALTY_WIRE_KEYS) == set(ProviderType)
    for provider_type, sampling in expected.items():
        payload = RequestPayloadBuilder.build_api_payload(request, provider_type)
        assert payload["extra_body"] == {**sampling, "chat_template_kwargs": {"enable_thinking": False}}
        assert "top_k" not in payload
        assert "repeat_penalty" not in payload or provider_type is not ProviderType.OPENAI_COMPATIBLE
        assert "repetition_penalty" not in payload or provider_type is ProviderType.OPENAI_COMPATIBLE


def test_repetition_penalty_without_chat_params_reaches_wire_payload() -> None:
    request = ChatCompletionRequest(messages=_base_messages(), model="sampling-model", repetition_penalty=1.1)

    payload = RequestPayloadBuilder.build_api_payload(request, ProviderType.LLAMA_CPP)

    assert payload["extra_body"] == {"repeat_penalty": 1.1}


def test_build_api_payload_includes_response_format_from_chat_params() -> None:
    request = ChatCompletionRequest(
        messages=_base_messages(),
        model="structured-model",
        chat_params=ChatParams.model_validate(
            {
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "response", "schema": {"type": "object"}},
                }
            }
        ),
    )

    payload = RequestPayloadBuilder.build_api_payload(request)

    assert payload["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "response", "schema": {"type": "object"}},
    }


def test_build_api_payload_omits_unset_response_format() -> None:
    request = ChatCompletionRequest(messages=_base_messages(), model="plain-model", chat_params=ChatParams(seed=1))

    payload = RequestPayloadBuilder.build_api_payload(request)

    assert "response_format" not in payload


def test_build_api_payload_prefers_chat_params_response_format_over_options() -> None:
    request = ChatCompletionRequest(
        messages=_base_messages(),
        model="structured-model",
        chat_params=ChatParams.model_validate({"response_format": {"type": "json_object"}}),
        options={"response_format": {"type": "text"}},
    )

    payload = RequestPayloadBuilder.build_api_payload(request)

    assert payload["response_format"] == {"type": "json_object"}
