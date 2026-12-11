"""Stored form of Decision request questions.

Identical to the System One API questions except that choice options are an ordered list: the part is
stored as JSONB, which does not preserve object key order, and the order a user entered options in matters.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Discriminator, Field, Tag, field_validator

from filomesa.domain.value_objects.system_one import (
    SYSTEM_ONE_MAX_CHOICE_OPTIONS,
    SystemOneChoiceTypeField,
    SystemOneCriterionText,
    SystemOneInstructions,
    SystemOneNoulQuestion,
    SystemOneOptionId,
    SystemOneQuestionType,
    SystemOneScoreQuestion,
    ensure_system_one_type,
    system_one_type_discriminator,
)


class DecisionChoiceOption(BaseModel):
    """One stored choice option; the list position is the order the user entered."""

    model_config = ConfigDict(extra="forbid")

    name: SystemOneOptionId
    description: SystemOneCriterionText = Field(default="", description="Empty when the user gave no description")


class DecisionChoiceQuestion(BaseModel):
    """Stored choice question. Options are an ordered list because JSONB does not preserve object key order."""

    model_config = ConfigDict(extra="forbid")

    type: SystemOneChoiceTypeField
    instructions: SystemOneInstructions
    options: list[DecisionChoiceOption] = Field(min_length=2, max_length=SYSTEM_ONE_MAX_CHOICE_OPTIONS)

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: SystemOneQuestionType) -> SystemOneQuestionType:
        return ensure_system_one_type(value, SystemOneQuestionType.CHOICE)

    @field_validator("options")
    @classmethod
    def _validate_unique_names(cls, value: list[DecisionChoiceOption]) -> list[DecisionChoiceOption]:
        names = [option.name for option in value]
        if len(set(names)) != len(names):
            raise ValueError("Choice option names must be unique within a question")
        return value


DecisionQuestion = Annotated[
    Annotated[DecisionChoiceQuestion, Tag(SystemOneQuestionType.CHOICE)]
    | Annotated[SystemOneScoreQuestion, Tag(SystemOneQuestionType.SCORE)]
    | Annotated[SystemOneNoulQuestion, Tag(SystemOneQuestionType.NOUL)],
    Discriminator(system_one_type_discriminator),
]
