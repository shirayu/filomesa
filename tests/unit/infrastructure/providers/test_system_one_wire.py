"""System One wire encoding/decoding against independent literal upstream fixtures."""

import base64
import copy
from collections.abc import Callable
from typing import Any

import httpx2 as httpx
import openai
import pytest

from filomesa.domain.errors.codes import ExternalApiErrorCode, ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.provider_message import ProviderImagePart
from filomesa.domain.value_objects.system_one import (
    SystemOneChoiceAnswer,
    SystemOneNoulAnswer,
    SystemOneQuestionType,
    SystemOneScoreAnswer,
)
from filomesa.domain.value_objects.system_one_provider import SystemOneProviderRequest
from filomesa.infrastructure.providers.openai_compatible import OpenAICompatibleProvider
from filomesa.infrastructure.providers.system_one import build_system_one_payload, decode_system_one_response

_USAGE = {"input_tokens": 1, "output_tokens": 0}

# Shape taken from llama.cpp tools/server/README.md (POST /v1/systemone).
_UPSTREAM_RESPONSE: dict[str, Any] = {
    "model": "openjev",
    "answers": {
        "route": {
            "type": "choice",
            "choice": "billing",
            "probabilities": {"billing": 0.9998, "shipping": 0.0001, "technical": 0.0001},
            "confidence": 0.9997,
        },
        "angry": {"type": "noul", "noul": 0.6328},
        "urgency": {
            "type": "score",
            "score": 2.0858,
            "legend": {"0": "can wait", "1": "this week", "2": "today", "3": "right now"},
            "probabilities": {"0": 0.0023, "1": 0.116, "2": 0.6753, "3": 0.2064},
            "confidence": 0.673,
        },
    },
    "usage": {"input_tokens": 239, "output_tokens": 0},
}


def test_request_payload_matches_upstream_shape() -> None:
    request = SystemOneProviderRequest.model_validate(
        {
            "model": "openjev",
            "state": '{"a":1}',
            "questions": {
                "route": {
                    "type": "choice",
                    "instructions": "Team?",
                    "criteria": {"billing": None, "shipping": "Parcels"},
                },
                "angry": {"type": "noul", "instructions": "Angry?"},
                "judged": {"type": "noul", "instructions": "True?", "criteria": {"true": "yes"}},
                "urgency": {"type": "score", "instructions": "Urgent?", "criteria": ["low", "high"]},
            },
            "images": [ProviderImagePart(data=b"\x89PNG", content_type="image/png")],
        }
    )

    assert build_system_one_payload(request) == {
        "model": "openjev",
        "state": '{"a":1}',
        "questions": {
            "route": {"type": "choice", "instructions": "Team?", "criteria": {"billing": None, "shipping": "Parcels"}},
            "angry": {"type": "noul", "instructions": "Angry?"},
            "judged": {"type": "noul", "instructions": "True?", "criteria": {"true": "yes"}},
            "urgency": {"type": "score", "instructions": "Urgent?", "criteria": ["low", "high"]},
        },
        "images": ["data:image/png;base64," + base64.b64encode(b"\x89PNG").decode()],
    }


def test_request_payload_omits_images_when_none() -> None:
    request = SystemOneProviderRequest.model_validate(
        {"model": "m", "state": "s", "questions": {"q": {"type": "noul", "instructions": "x"}}}
    )
    assert "images" not in build_system_one_payload(request)


def test_decodes_each_answer_type_with_ordered_score_levels() -> None:
    decoded = decode_system_one_response(_UPSTREAM_RESPONSE)

    route = decoded.answers["route"]
    assert isinstance(route, SystemOneChoiceAnswer)
    assert (route.choice, route.confidence) == ("billing", 0.9997)
    assert route.probabilities == {"billing": 0.9998, "shipping": 0.0001, "technical": 0.0001}
    angry = decoded.answers["angry"]
    assert isinstance(angry, SystemOneNoulAnswer)
    assert angry.noul == 0.6328
    urgency = decoded.answers["urgency"]
    assert isinstance(urgency, SystemOneScoreAnswer)
    assert urgency.legend == ["can wait", "this week", "today", "right now"]
    assert urgency.probabilities == [0.0023, 0.116, 0.6753, 0.2064]
    assert (decoded.usage.input_tokens, decoded.usage.output_tokens) == (239, 0)


def test_score_levels_are_ordered_numerically_not_lexically() -> None:
    levels = {str(index): f"l{index}" for index in range(11)}
    body = {
        "answers": {
            "q": {
                "type": "score",
                "score": 1.0,
                "legend": levels,
                "probabilities": dict.fromkeys(levels, 1 / 11),
            }
        },
        "usage": {"input_tokens": 1, "output_tokens": 0},
    }
    answer = decode_system_one_response(body).answers["q"]
    assert isinstance(answer, SystemOneScoreAnswer)
    assert answer.legend == [f"l{index}" for index in range(11)]


def _drop_usage(body: dict[str, Any]) -> None:
    body.pop("usage")


def _noul_out_of_range(body: dict[str, Any]) -> None:
    body["answers"]["angry"].update(noul=1.5)


def _noul_nan(body: dict[str, Any]) -> None:
    body["answers"]["angry"].update(noul=float("nan"))


def _noul_with_choice_type(body: dict[str, Any]) -> None:
    body["answers"]["angry"].update(type="choice")


def _score_legend_gap(body: dict[str, Any]) -> None:
    body["answers"]["urgency"]["legend"].pop("3")


def _score_probability_extra_level(body: dict[str, Any]) -> None:
    body["answers"]["urgency"]["probabilities"].update({"7": 0.0})


def _score_legend_non_index_key(body: dict[str, Any]) -> None:
    body["answers"]["urgency"]["legend"].update({"x": "bad"})


def _choice_without_selection(body: dict[str, Any]) -> None:
    body["answers"]["route"].pop("choice")


def _answers_not_an_object(body: dict[str, Any]) -> None:
    body.update(answers=[])


@pytest.mark.parametrize(
    "mutate",
    [
        _drop_usage,
        _noul_out_of_range,
        _noul_nan,
        _noul_with_choice_type,
        _score_legend_gap,
        _score_probability_extra_level,
        _score_legend_non_index_key,
        _choice_without_selection,
        _answers_not_an_object,
    ],
)
def test_malformed_upstream_bodies_raise_upstream_response_error(mutate: Callable[[dict[str, Any]], None]) -> None:
    body = copy.deepcopy(_UPSTREAM_RESPONSE)
    mutate(body)
    with pytest.raises(AppException) as raised:
        decode_system_one_response(body)
    assert raised.value.error_code is ProviderErrorCode.UPSTREAM_RESPONSE_INVALID


def test_non_object_body_is_rejected() -> None:
    with pytest.raises(AppException) as raised:
        decode_system_one_response("not json object")
    assert raised.value.error_code is ProviderErrorCode.UPSTREAM_RESPONSE_INVALID


class _RecordingClient:
    """Stand-in for AsyncOpenAI that records raw `post` calls."""

    def __init__(self, result: object = None, error: Exception | None = None) -> None:
        self.calls: list[tuple[str, object, object]] = []
        self._result = result
        self._error = error

    async def post(self, path: str, *, cast_to: object, body: object) -> object:
        self.calls.append((path, cast_to, body))
        if self._error is not None:
            raise self._error
        return self._result


def _provider(client: _RecordingClient) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(client, None)  # pyright: ignore[reportArgumentType]  # recording stand-in


_REQUEST = SystemOneProviderRequest.model_validate(
    {"model": "openjev", "state": "s", "questions": {"angry": {"type": "noul", "instructions": "Angry?"}}}
)


@pytest.mark.asyncio
async def test_provider_posts_to_systemone_and_decodes() -> None:
    client = _RecordingClient(result={"answers": {"angry": {"type": "noul", "noul": 0.5}}, "usage": _USAGE})

    response = await _provider(client).complete_system_one(_REQUEST)

    assert [(path, body) for path, _, body in client.calls] == [("/systemone", build_system_one_payload(_REQUEST))]
    assert response.answers["angry"] == SystemOneNoulAnswer(type=SystemOneQuestionType.NOUL, noul=0.5)


@pytest.mark.asyncio
async def test_provider_maps_upstream_501_and_timeout_to_canonical_errors() -> None:
    http_request = httpx.Request("POST", "http://upstream/v1/systemone")
    not_implemented = openai.APIStatusError(
        "not a decision model",
        response=httpx.Response(501, request=http_request, json={"error": {"message": "not a decision model"}}),
        body={"error": {"message": "not a decision model"}},
    )
    with pytest.raises(AppException) as raised:
        await _provider(_RecordingClient(error=not_implemented)).complete_system_one(_REQUEST)
    assert raised.value.error_code is ExternalApiErrorCode.OPENAI_ERROR

    with pytest.raises(AppException) as raised:
        await _provider(_RecordingClient(error=openai.APITimeoutError(request=http_request))).complete_system_one(
            _REQUEST
        )
    assert raised.value.error_code is ExternalApiErrorCode.OPENAI_TIMEOUT


@pytest.mark.asyncio
async def test_provider_rejects_unexpected_body() -> None:
    with pytest.raises(AppException) as raised:
        await _provider(_RecordingClient(result={"answers": {}})).complete_system_one(_REQUEST)
    assert raised.value.error_code is ProviderErrorCode.UPSTREAM_RESPONSE_INVALID
