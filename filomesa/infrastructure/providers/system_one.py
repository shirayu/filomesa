"""System One wire encoding and decoding for llama.cpp-compatible upstreams.

The provider adapter owns the upstream wire shape: questions are an id-keyed object, images
are data URLs, and score answers key their legend and probabilities by level index. Decoding
here is structural only; correspondence to the submitted questions belongs to the use case.
"""

import base64
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Discriminator, Field, Tag, TypeAdapter, ValidationError, field_validator

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.json_types import JsonObject
from filomesa.domain.value_objects.provider_message import ProviderImagePart
from filomesa.domain.value_objects.system_one import (
    SystemOneAnswer,
    SystemOneChoiceAnswer,
    SystemOneChoiceQuestion,
    SystemOneChoiceTypeField,
    SystemOneNoulAnswer,
    SystemOneNoulQuestion,
    SystemOneNoulTypeField,
    SystemOneOptionId,
    SystemOneProbability,
    SystemOneQuestion,
    SystemOneQuestionId,
    SystemOneQuestionType,
    SystemOneScoreAnswer,
    SystemOneScoreTypeField,
    SystemOneUsage,
    ensure_system_one_type,
    system_one_type_discriminator,
)
from filomesa.domain.value_objects.system_one_provider import SystemOneProviderRequest, SystemOneProviderResponse

_INVALID_RESPONSE_MESSAGE = "The provider returned a malformed System One response"


def _data_url(image: ProviderImagePart) -> str:
    return f"data:{image.content_type};base64,{base64.b64encode(image.data).decode('ascii')}"


def _question_payload(question: SystemOneQuestion) -> JsonObject:
    payload: JsonObject = {"type": question.type.value, "instructions": question.instructions}
    if isinstance(question, SystemOneChoiceQuestion):
        payload["criteria"] = dict(question.criteria)
    elif isinstance(question, SystemOneNoulQuestion):
        if question.criteria is not None:
            payload["criteria"] = question.criteria.model_dump(exclude_none=True)
    else:
        payload["criteria"] = list(question.criteria)
    return payload


def build_system_one_payload(request: SystemOneProviderRequest) -> JsonObject:
    """Encode a provider request; only resolved image bytes become upstream media."""
    payload: JsonObject = {
        "model": request.model,
        "state": request.state,
        "questions": {question_id: _question_payload(question) for question_id, question in request.questions.items()},
    }
    if request.images:
        payload["images"] = [_data_url(image) for image in request.images]
    return payload


class _RawChoiceAnswer(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: SystemOneChoiceTypeField
    choice: SystemOneOptionId
    probabilities: dict[SystemOneOptionId, SystemOneProbability]
    confidence: SystemOneProbability | None = None

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: SystemOneQuestionType) -> SystemOneQuestionType:
        return ensure_system_one_type(value, SystemOneQuestionType.CHOICE)


class _RawScoreAnswer(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: SystemOneScoreTypeField
    score: float = Field(ge=0, allow_inf_nan=False)
    legend: dict[str, str]
    probabilities: dict[str, SystemOneProbability]
    confidence: SystemOneProbability | None = None

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: SystemOneQuestionType) -> SystemOneQuestionType:
        return ensure_system_one_type(value, SystemOneQuestionType.SCORE)


class _RawNoulAnswer(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: SystemOneNoulTypeField
    noul: SystemOneProbability

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: SystemOneQuestionType) -> SystemOneQuestionType:
        return ensure_system_one_type(value, SystemOneQuestionType.NOUL)


class _RawUsage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)


class _RawResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    answers: dict[
        SystemOneQuestionId,
        Annotated[
            Annotated[_RawChoiceAnswer, Tag(SystemOneQuestionType.CHOICE)]
            | Annotated[_RawScoreAnswer, Tag(SystemOneQuestionType.SCORE)]
            | Annotated[_RawNoulAnswer, Tag(SystemOneQuestionType.NOUL)],
            Discriminator(system_one_type_discriminator),
        ],
    ]
    usage: _RawUsage


_RAW_RESPONSE_ADAPTER: TypeAdapter[_RawResponse] = TypeAdapter(_RawResponse)


def _invalid() -> AppException:
    return AppException(ProviderErrorCode.UPSTREAM_RESPONSE_INVALID, _INVALID_RESPONSE_MESSAGE)


def _level_keys(values: dict[str, str] | dict[str, float]) -> list[str]:
    """Return the level-index keys in order; they must be exactly 0..n-1."""
    expected = [str(index) for index in range(len(values))]
    if set(values) != set(expected):
        raise _invalid()
    return expected


def _decode_score(answer: _RawScoreAnswer) -> SystemOneScoreAnswer:
    legend_keys = _level_keys(answer.legend)
    probability_keys = _level_keys(answer.probabilities)
    if legend_keys != probability_keys:
        raise _invalid()
    return SystemOneScoreAnswer(
        type=SystemOneQuestionType.SCORE,
        score=answer.score,
        legend=[answer.legend[key] for key in legend_keys],
        probabilities=[answer.probabilities[key] for key in probability_keys],
        confidence=answer.confidence,
    )


def decode_system_one_response(raw: object) -> SystemOneProviderResponse:
    """Decode an upstream body into the typed contract or raise the canonical upstream-response error."""
    try:
        decoded = _RAW_RESPONSE_ADAPTER.validate_python(raw)
    except ValidationError as exc:
        raise _invalid() from exc
    answers: dict[SystemOneQuestionId, SystemOneAnswer] = {}
    for question_id, answer in decoded.answers.items():
        if isinstance(answer, _RawScoreAnswer):
            answers[question_id] = _decode_score(answer)
        elif isinstance(answer, _RawChoiceAnswer):
            answers[question_id] = SystemOneChoiceAnswer(**answer.model_dump())
        else:
            answers[question_id] = SystemOneNoulAnswer(**answer.model_dump())
    return SystemOneProviderResponse(
        answers=answers,
        usage=SystemOneUsage(input_tokens=decoded.usage.input_tokens, output_tokens=decoded.usage.output_tokens),
    )
