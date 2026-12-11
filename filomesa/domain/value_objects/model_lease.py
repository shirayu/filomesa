"""Backend-owned model lease value objects."""

import uuid
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.identifiers import UserId, WireModelId
from filomesa.domain.value_objects.model_identifier import ModelIdentifier

MODEL_LEASE_TTL = timedelta(seconds=60)
MODEL_LEASE_COORDINATION_TIMEOUT = timedelta(seconds=3)
MODEL_LEASE_PROVIDER_KEEP_ALIVE_CADENCE = timedelta(seconds=30)

ModelLeaseId = Annotated[uuid.UUID, Field(description="Opaque server-generated model lease identifier")]
ModelLeaseOwnerId = Annotated[uuid.UUID, Field(description="Opaque frontend runtime owner identifier")]
ModelLeaseCommandId = Annotated[uuid.UUID, Field(description="Owner-scoped model lease command identifier")]
ModelLeaseControlRevision = Annotated[
    int,
    Field(ge=1, description="Monotonic user/model model-lease control revision"),
]


class ModelLeaseErrorKind(StrEnum):
    """Closed operation outcomes used by the lease API boundary."""

    LEASE_NOT_FOUND = "lease_not_found"
    LEASE_EXPIRED = "lease_expired"
    LEASE_NOT_OWNED = "lease_not_owned"
    CONTROL_REVISION_CONFLICT = "control_revision_conflict"
    COORDINATION_TIMEOUT = "coordination_timeout"
    MODEL_MANAGEMENT_UNAVAILABLE = "model_management_unavailable"


class ModelLeaseProviderFailureState(StrEnum):
    """Closed provider-control failure states, kept separate from lease active/expired state.

    Per runtime-contract.json ``provider_failure``: a state here reflects only the
    outcome of the most recent provider call for one model and never extends or
    substitutes for the lease's own DB-clock expiry.
    """

    HEALTHY = "healthy"
    LOAD_FAILED = "load-failed"
    KEEP_ALIVE_FAILED = "keep-alive-failed"
    UNLOAD_FAILED = "unload-failed"
    RETRY_PENDING = "retry-pending"
    UNAVAILABLE = "unavailable"


class ModelLeaseProviderFailure(BaseModel):
    """Current provider-control failure projection for one canonical model."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    model_identifier: ModelIdentifier
    state: ModelLeaseProviderFailureState
    updated_at: datetime

    @property
    def model_id(self) -> WireModelId:
        """Return the canonical public model reference."""
        return self.model_identifier.to_wire_value()


class ModelLease(BaseModel):
    """Persisted lease projection, including its authenticated owner."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    lease_id: ModelLeaseId
    user_id: UserId
    model_identifier: ModelIdentifier
    owner_id: ModelLeaseOwnerId
    control_revision: ModelLeaseControlRevision
    expires_at: datetime

    @property
    def model_id(self) -> WireModelId:
        """Return the canonical public model reference."""
        return self.model_identifier.to_wire_value()

    def is_active_at(self, now: datetime) -> bool:
        """Use the strict DB-clock boundary required by the contract."""
        return now < self.expires_at


class ModelLeaseControl(BaseModel):
    """Canonical control revision for one authenticated user and model."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    user_id: UserId
    model_identifier: ModelIdentifier
    control_revision: ModelLeaseControlRevision

    @property
    def model_id(self) -> WireModelId:
        """Return the canonical public model reference."""
        return self.model_identifier.to_wire_value()


class ModelLeaseListProjection(BaseModel):
    """Active leases and control revisions for one user's requested scope."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    leases: list[ModelLease]
    controls: list[ModelLeaseControl]


class ModelLeaseCommandResult(BaseModel):
    """Durable response snapshot for an acquire retry."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    user_id: UserId
    owner_id: ModelLeaseOwnerId
    model_identifier: ModelIdentifier
    command_id: ModelLeaseCommandId
    lease_id: ModelLeaseId
    control_revision: ModelLeaseControlRevision
    expires_at: datetime

    def as_lease(self) -> ModelLease:
        """Reconstruct the exact lease result returned by the first command."""
        return ModelLease(
            lease_id=self.lease_id,
            user_id=self.user_id,
            model_identifier=self.model_identifier,
            owner_id=self.owner_id,
            control_revision=self.control_revision,
            expires_at=self.expires_at,
        )


def generate_model_lease_id() -> ModelLeaseId:
    """Generate an opaque server-side lease identity."""
    return uuid.uuid4()
