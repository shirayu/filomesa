"""System One response schema."""

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.identifiers import WireModelId
from filomesa.domain.value_objects.system_one import SystemOneAnswer, SystemOneQuestionId, SystemOneUsage


class SystemOneResponse(BaseModel):
    """Typed answers keyed by question ID.

    Probabilities and confidence come from the decision model as-is. They are scaled by the model
    file and are not guaranteed to be calibrated for the caller's data; apply any threshold in the
    calling application.
    """

    model_config = ConfigDict(extra="forbid")

    model: WireModelId = Field(description="Provider-qualified model reference that answered")
    answers: dict[SystemOneQuestionId, SystemOneAnswer] = Field(
        description="One answer per submitted question, of the same type as the question"
    )
    usage: SystemOneUsage
