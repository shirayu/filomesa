"""Tests for the backend-owned model lease value objects."""

import uuid
from datetime import UTC, datetime, timedelta

from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import (
    MODEL_LEASE_COORDINATION_TIMEOUT,
    MODEL_LEASE_PROVIDER_KEEP_ALIVE_CADENCE,
    MODEL_LEASE_TTL,
    ModelLease,
    ModelLeaseCommandResult,
    ModelLeaseErrorKind,
)


def _lease() -> ModelLease:
    return ModelLease(
        lease_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        model_identifier=ModelIdentifier.parse("provider/model"),
        owner_id=uuid.uuid4(),
        control_revision=1,
        expires_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def test_lease_contract_uses_fixed_timing_and_strict_expiry() -> None:
    assert MODEL_LEASE_TTL == timedelta(seconds=60)
    assert MODEL_LEASE_COORDINATION_TIMEOUT == timedelta(seconds=3)
    assert MODEL_LEASE_PROVIDER_KEEP_ALIVE_CADENCE == timedelta(seconds=30)
    assert MODEL_LEASE_PROVIDER_KEEP_ALIVE_CADENCE < MODEL_LEASE_TTL
    lease = _lease()

    assert not lease.is_active_at(lease.expires_at)
    assert lease.is_active_at(lease.expires_at - timedelta(microseconds=1))


def test_acquire_retry_snapshot_reconstructs_exact_first_result() -> None:
    lease = _lease()
    command = ModelLeaseCommandResult(
        user_id=lease.user_id,
        owner_id=lease.owner_id,
        model_identifier=lease.model_identifier,
        command_id=uuid.uuid4(),
        lease_id=lease.lease_id,
        control_revision=lease.control_revision,
        expires_at=lease.expires_at,
    )

    assert command.as_lease() == lease


def test_error_vocabulary_is_closed() -> None:
    assert {item.value for item in ModelLeaseErrorKind} == {
        "lease_not_found",
        "lease_expired",
        "lease_not_owned",
        "control_revision_conflict",
        "coordination_timeout",
        "model_management_unavailable",
    }
