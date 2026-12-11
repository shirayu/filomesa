"""Model lease request schemas."""

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.identifiers import WireModelId
from filomesa.domain.value_objects.model_lease import (
    ModelLeaseCommandId,
    ModelLeaseControlRevision,
    ModelLeaseOwnerId,
)


class AcquireModelLeaseRequest(BaseModel):
    """Request schema for acquiring or reacquiring a model lease."""

    model_config = ConfigDict(extra="forbid")

    model_id: WireModelId = Field(description="Public model reference to lease")
    owner_id: ModelLeaseOwnerId = Field(description="Opaque frontend runtime owner identifier")
    command_id: ModelLeaseCommandId = Field(description="Owner-scoped retry identity for this acquire command")
    expected_control_revision: ModelLeaseControlRevision | None = Field(
        default=None,
        description="Control revision required when recovering an existing frontend lease intent",
    )


class ReleaseAllModelLeasesRequest(BaseModel):
    """Request schema for conditional release of every owner lease for one model."""

    model_config = ConfigDict(extra="forbid")

    model_id: WireModelId = Field(description="Public model reference to release")
    expected_control_revision: ModelLeaseControlRevision = Field(
        description="Current control revision observed before the confirmation",
    )
