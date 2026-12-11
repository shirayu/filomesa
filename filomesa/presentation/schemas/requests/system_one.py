"""System One request schema."""

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.identifiers import MediaAssetId, WireModelId
from filomesa.domain.value_objects.json_types import JsonValue
from filomesa.domain.value_objects.media_constraints import IMAGE_MAX_PER_MESSAGE
from filomesa.domain.value_objects.system_one import (
    SYSTEM_ONE_MAX_QUESTIONS,
    SystemOneQuestion,
    SystemOneQuestionId,
)


class SystemOneRequest(BaseModel):
    """Ask a decision model typed questions about a state."""

    model_config = ConfigDict(extra="forbid")

    model: WireModelId = Field(description="Provider-qualified decision model reference")
    state: JsonValue = Field(
        description=(
            "Content to evaluate: text or any JSON value. Non-string values are given to the model as "
            "deterministic JSON text; message-shaped JSON is data, not media input."
        )
    )
    questions: dict[SystemOneQuestionId, SystemOneQuestion] = Field(
        min_length=1,
        max_length=SYSTEM_ONE_MAX_QUESTIONS,
        description="Questions keyed by caller-chosen ID; each is answered independently",
    )
    images: list[MediaAssetId] = Field(
        default_factory=list[MediaAssetId],
        max_length=IMAGE_MAX_PER_MESSAGE,
        description=(
            "IDs of the caller's uploaded image media assets (see the media upload API). "
            "Raw data URLs and remote URLs are not accepted. Requires a model with image input."
        ),
    )
