"""Projection contracts for model lease response schemas."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import ModelLease, ModelLeaseControl
from filomesa.presentation.schemas.responses.model_lease import (
    ModelLeaseControlResponse,
    ModelLeaseResponse,
)


def test_control_projection_carries_the_model_and_revision() -> None:
    model_identifier = ModelIdentifier.parse("provider/leased-model")
    control = ModelLeaseControl(
        user_id=uuid.uuid4(),
        model_identifier=model_identifier,
        control_revision=7,
    )

    response = ModelLeaseControlResponse.from_control(control)

    assert response.model_id == model_identifier.to_wire_value()
    assert response.control_revision == 7


def test_control_projection_does_not_expose_the_authenticated_user() -> None:
    """The control row is user-scoped, so its owner must not reach the wire."""
    control = ModelLeaseControl(
        user_id=uuid.uuid4(),
        model_identifier=ModelIdentifier.parse("provider/leased-model"),
        control_revision=1,
    )

    response = ModelLeaseControlResponse.from_control(control)

    assert "user_id" not in response.model_dump()
    assert "user_id" not in ModelLeaseControlResponse.model_fields


def test_lease_projection_does_not_expose_the_authenticated_user() -> None:
    model_identifier = ModelIdentifier.parse("provider/leased-model")
    lease = ModelLease(
        lease_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        owner_id=uuid.uuid4(),
        model_identifier=model_identifier,
        expires_at=datetime.now(UTC),
        control_revision=3,
    )

    response = ModelLeaseResponse.from_lease(lease)

    assert response.model_id == model_identifier.to_wire_value()
    assert response.control_revision == 3
    assert "user_id" not in response.model_dump()
    assert "user_id" not in ModelLeaseResponse.model_fields
