"""Model lease response schemas."""

from datetime import datetime

from pydantic import BaseModel

from filomesa.domain.value_objects.identifiers import WireModelId
from filomesa.domain.value_objects.model_lease import (
    ModelLease,
    ModelLeaseControl,
    ModelLeaseControlRevision,
    ModelLeaseId,
    ModelLeaseOwnerId,
    ModelLeaseProviderFailure,
    ModelLeaseProviderFailureState,
)


class ModelLeaseResponse(BaseModel):
    """Public projection of a model lease, excluding the authenticated owner's user ID."""

    lease_id: ModelLeaseId
    model_id: WireModelId
    owner_id: ModelLeaseOwnerId
    expires_at: datetime
    control_revision: ModelLeaseControlRevision

    @classmethod
    def from_lease(cls, lease: ModelLease) -> ModelLeaseResponse:
        """Project a persisted lease to its public API shape."""
        return cls(
            lease_id=lease.lease_id,
            model_id=lease.model_id,
            owner_id=lease.owner_id,
            expires_at=lease.expires_at,
            control_revision=lease.control_revision,
        )


class ModelLeaseControlResponse(BaseModel):
    """Public projection of a model lease control revision."""

    model_id: WireModelId
    control_revision: ModelLeaseControlRevision

    @classmethod
    def from_control(cls, control: ModelLeaseControl) -> ModelLeaseControlResponse:
        """Project a control row without exposing the authenticated user ID."""
        return cls(model_id=control.model_id, control_revision=control.control_revision)


class ListModelLeasesResponse(BaseModel):
    """Response schema for listing the authenticated user's active leases."""

    leases: list[ModelLeaseResponse]
    controls: list[ModelLeaseControlResponse]


class ReleaseModelLeaseResponse(BaseModel):
    """Response schema for a best-effort model lease release."""

    released: bool


class ReleaseAllModelLeasesResponse(BaseModel):
    """Response for a successful conditional release-all command."""

    model_id: WireModelId
    released_count: int
    control_revision: ModelLeaseControlRevision


class ModelLeaseProviderFailureResponse(BaseModel):
    """Public projection of the most recent provider-control outcome for one model.

    Independent of lease active/expired state: see runtime-contract.json
    ``provider_failure``.
    """

    model_id: WireModelId
    state: ModelLeaseProviderFailureState
    updated_at: datetime

    @classmethod
    def from_failure(cls, failure: ModelLeaseProviderFailure) -> ModelLeaseProviderFailureResponse:
        """Project a persisted provider-control failure to its public API shape."""
        return cls(
            model_id=failure.model_id,
            state=failure.state,
            updated_at=failure.updated_at,
        )


class ListModelLeaseProviderFailuresResponse(BaseModel):
    """Response schema for listing the current provider-control failure projection."""

    failures: list[ModelLeaseProviderFailureResponse]
