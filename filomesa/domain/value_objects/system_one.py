"""System One (typed decision) request and response contract.

System One asks a decision model typed questions about a ``state`` and returns one typed
answer per question. The values here are the closed contract shared by the public API,
the use case, and provider adapters. Probabilities and confidence are upstream values
that are not guaranteed to be calibrated for the caller's data.
"""

from __future__ import annotations

import json
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Discriminator, Field, Tag, WithJsonSchema, field_validator

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import TokenCount
from filomesa.domain.value_objects.json_types import JsonValue

SYSTEM_ONE_MAX_QUESTIONS = 32
SYSTEM_ONE_MAX_CHOICE_OPTIONS = 255
SYSTEM_ONE_MIN_SCORE_LEVELS = 2
SYSTEM_ONE_MAX_SCORE_LEVELS = 10
# Upstream serializes probabilities with a few decimals, so a distribution sums to one
# only within serialization rounding. Anything farther off is a malformed answer.
SYSTEM_ONE_PROBABILITY_SUM_TOLERANCE = 0.01


class SystemOneQuestionType(StrEnum):
    """Closed question-type vocabulary."""

    CHOICE = "choice"
    SCORE = "score"
    NOUL = "noul"


SystemOneChoiceTypeField = Annotated[
    SystemOneQuestionType,
    WithJsonSchema({"type": "string", "const": SystemOneQuestionType.CHOICE.value}),
]
SystemOneScoreTypeField = Annotated[
    SystemOneQuestionType,
    WithJsonSchema({"type": "string", "const": SystemOneQuestionType.SCORE.value}),
]
SystemOneNoulTypeField = Annotated[
    SystemOneQuestionType,
    WithJsonSchema({"type": "string", "const": SystemOneQuestionType.NOUL.value}),
]


def ensure_system_one_type(value: SystemOneQuestionType, expected: SystemOneQuestionType) -> SystemOneQuestionType:
    """Pin a discriminator field to the single type its model represents."""
    if value is not expected:
        raise AppException(ValidationErrorCode.FIELD_INVALID, f"type must be {expected.value}")
    return value


def system_one_type_discriminator(value: object) -> str:
    """Return the raw ``type`` of a payload or model; unknown values match no union member."""
    raw: object = value.get("type") if isinstance(value, dict) else getattr(value, "type", None)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]  # opaque payload
    return str(raw)  # pyright: ignore[reportUnknownArgumentType]  # raw is an opaque payload value


SystemOneQuestionId = Annotated[
    str,
    Field(min_length=1, max_length=64, description="Caller-chosen question identifier, unique within a request"),
]
SystemOneOptionId = Annotated[
    str,
    Field(min_length=1, max_length=128, description="Caller-chosen choice option identifier, unique within a question"),
]
SystemOneInstructions = Annotated[str, Field(min_length=1, max_length=8192, description="The question to answer")]
SystemOneCriterionText = Annotated[str, Field(max_length=1024, description="Description of one answer")]
SystemOneProbability = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class SystemOneNoulCriteria(BaseModel):
    """Optional descriptions of the yes and no answers of a ``noul`` question."""

    model_config = ConfigDict(extra="forbid")

    true: SystemOneCriterionText | None = None
    false: SystemOneCriterionText | None = None


class SystemOneChoiceQuestion(BaseModel):
    """Pick one option from a closed set."""

    model_config = ConfigDict(extra="forbid")

    type: SystemOneChoiceTypeField
    instructions: SystemOneInstructions
    criteria: dict[SystemOneOptionId, SystemOneCriterionText | None] = Field(
        min_length=2,
        max_length=SYSTEM_ONE_MAX_CHOICE_OPTIONS,
        description="Options mapped to optional descriptions",
    )

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: SystemOneQuestionType) -> SystemOneQuestionType:
        return ensure_system_one_type(value, SystemOneQuestionType.CHOICE)


class SystemOneScoreQuestion(BaseModel):
    """Rate on an ordered scale, lowest level first."""

    model_config = ConfigDict(extra="forbid")

    type: SystemOneScoreTypeField
    instructions: SystemOneInstructions
    criteria: list[Annotated[str, Field(min_length=1, max_length=1024)]] = Field(
        min_length=SYSTEM_ONE_MIN_SCORE_LEVELS,
        max_length=SYSTEM_ONE_MAX_SCORE_LEVELS,
        description="Level descriptions, lowest level first",
    )

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: SystemOneQuestionType) -> SystemOneQuestionType:
        return ensure_system_one_type(value, SystemOneQuestionType.SCORE)


class SystemOneNoulQuestion(BaseModel):
    """Judge whether a statement is true."""

    model_config = ConfigDict(extra="forbid")

    type: SystemOneNoulTypeField
    instructions: SystemOneInstructions
    criteria: SystemOneNoulCriteria | None = None

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: SystemOneQuestionType) -> SystemOneQuestionType:
        return ensure_system_one_type(value, SystemOneQuestionType.NOUL)


SystemOneQuestion = Annotated[
    Annotated[SystemOneChoiceQuestion, Tag(SystemOneQuestionType.CHOICE)]
    | Annotated[SystemOneScoreQuestion, Tag(SystemOneQuestionType.SCORE)]
    | Annotated[SystemOneNoulQuestion, Tag(SystemOneQuestionType.NOUL)],
    Discriminator(system_one_type_discriminator),
]


class SystemOneChoiceAnswer(BaseModel):
    """Selected option with the probability of every option."""

    model_config = ConfigDict(extra="forbid")

    type: SystemOneChoiceTypeField
    choice: SystemOneOptionId = Field(description="Option with the highest probability")
    probabilities: dict[SystemOneOptionId, SystemOneProbability] = Field(
        description="Probability of each option; uncalibrated"
    )
    confidence: SystemOneProbability | None = Field(
        default=None, description="Upstream confidence, 0 when all options are equally likely; uncalibrated"
    )

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: SystemOneQuestionType) -> SystemOneQuestionType:
        return ensure_system_one_type(value, SystemOneQuestionType.CHOICE)


class SystemOneScoreAnswer(BaseModel):
    """Expected level, which may fall between two levels, with per-level probabilities."""

    model_config = ConfigDict(extra="forbid")

    type: SystemOneScoreTypeField
    score: float = Field(ge=0, allow_inf_nan=False, description="Probability-weighted expected level index")
    legend: list[str] = Field(description="Level descriptions, lowest level first")
    probabilities: list[SystemOneProbability] = Field(description="Probability of each level, lowest level first")
    confidence: SystemOneProbability | None = Field(default=None, description="Upstream confidence; uncalibrated")

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: SystemOneQuestionType) -> SystemOneQuestionType:
        return ensure_system_one_type(value, SystemOneQuestionType.SCORE)


class SystemOneNoulAnswer(BaseModel):
    """Probability that the statement is true."""

    model_config = ConfigDict(extra="forbid")

    type: SystemOneNoulTypeField
    noul: SystemOneProbability = Field(description="Probability that the answer is true; uncalibrated")

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: SystemOneQuestionType) -> SystemOneQuestionType:
        return ensure_system_one_type(value, SystemOneQuestionType.NOUL)


SystemOneAnswer = Annotated[
    Annotated[SystemOneChoiceAnswer, Tag(SystemOneQuestionType.CHOICE)]
    | Annotated[SystemOneScoreAnswer, Tag(SystemOneQuestionType.SCORE)]
    | Annotated[SystemOneNoulAnswer, Tag(SystemOneQuestionType.NOUL)],
    Discriminator(system_one_type_discriminator),
]


class SystemOneUsage(BaseModel):
    """Token accounting reported by the decision model."""

    model_config = ConfigDict(extra="forbid")

    input_tokens: TokenCount
    output_tokens: TokenCount


def serialize_system_one_state(state: JsonValue) -> str:
    """Return the upstream state text: strings pass through, other JSON becomes deterministic JSON text."""
    if isinstance(state, str):
        return state
    try:
        return json.dumps(state, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except ValueError as exc:
        raise AppException(ValidationErrorCode.FIELD_INVALID, "state must be finite JSON") from exc
