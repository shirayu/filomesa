"""Provider-bound System One values; kept apart from the persisted contract so chat parts can reuse it."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.identifiers import ProviderModelId
from filomesa.domain.value_objects.provider_message import ProviderImagePart
from filomesa.domain.value_objects.system_one import (
    SystemOneAnswer,
    SystemOneQuestion,
    SystemOneQuestionId,
    SystemOneUsage,
)


class SystemOneProviderRequest(BaseModel):
    """Provider-bound System One request; media is already resolved to bytes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    model: ProviderModelId
    state: str
    questions: dict[SystemOneQuestionId, SystemOneQuestion]
    images: list[ProviderImagePart] = Field(default_factory=list[ProviderImagePart])


class SystemOneProviderResponse(BaseModel):
    """Structurally valid upstream response; correspondence to the request is validated by the use case."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    answers: dict[SystemOneQuestionId, SystemOneAnswer]
    usage: SystemOneUsage
