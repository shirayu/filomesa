"""Validated factories for semantic scalar values used by backend tests."""

from __future__ import annotations

import uuid

from pydantic import TypeAdapter

from filomesa.domain.value_objects.identifiers import (
    ActionFence,
    MessageId,
    SessionRevision,
    SettlementGeneration,
    WireModelId,
    WriteEpochId,
)
from filomesa.domain.value_objects.runtime_cutover_identifiers import ReleaseGeneration

_SESSION_REVISION_ADAPTER: TypeAdapter[SessionRevision] = TypeAdapter(SessionRevision)
_ACTION_FENCE_ADAPTER: TypeAdapter[ActionFence] = TypeAdapter(ActionFence)
_SETTLEMENT_GENERATION_ADAPTER: TypeAdapter[SettlementGeneration] = TypeAdapter(SettlementGeneration)
_MESSAGE_ID_ADAPTER: TypeAdapter[MessageId] = TypeAdapter(MessageId)
_WIRE_MODEL_ID_ADAPTER: TypeAdapter[WireModelId] = TypeAdapter(WireModelId)
_WRITE_EPOCH_ID_ADAPTER: TypeAdapter[WriteEpochId] = TypeAdapter(WriteEpochId)
_RELEASE_GENERATION_ADAPTER: TypeAdapter[ReleaseGeneration] = TypeAdapter(ReleaseGeneration)


def make_session_revision(value: int = 1) -> SessionRevision:
    """Return a validation-backed session revision for a test fixture."""
    return _SESSION_REVISION_ADAPTER.validate_python(value)


def make_action_fence(value: int = 1) -> ActionFence:
    """Return a validation-backed durable action fence for a test fixture."""
    return _ACTION_FENCE_ADAPTER.validate_python(value)


def make_settlement_generation(value: int = 1) -> SettlementGeneration:
    """Return a validation-backed settlement generation for a test fixture."""
    return _SETTLEMENT_GENERATION_ADAPTER.validate_python(value)


def make_message_id(value: uuid.UUID | str | None = None) -> MessageId:
    """Return a validation-backed message identifier for a test fixture."""
    return _MESSAGE_ID_ADAPTER.validate_python(value or uuid.uuid4())


def validate_message_id(value: object) -> MessageId:
    """Validate an existing value as a message identifier at a fixture boundary."""
    return _MESSAGE_ID_ADAPTER.validate_python(value)


def make_wire_model_id(value: str = "provider/model") -> WireModelId:
    """Return a validation-backed provider model identifier for a test fixture."""
    return _WIRE_MODEL_ID_ADAPTER.validate_python(value)


def make_write_epoch_id(value: uuid.UUID | str | None = None) -> WriteEpochId:
    """Return a validation-backed runtime write epoch identifier for a test fixture."""
    return _WRITE_EPOCH_ID_ADAPTER.validate_python(value if value is not None else uuid.uuid4())


def make_release_generation(value: object = 1) -> ReleaseGeneration:
    """Return a validation-backed cutover release generation for a test fixture."""
    return _RELEASE_GENERATION_ADAPTER.validate_python(value)


__all__ = [
    "make_action_fence",
    "make_message_id",
    "make_release_generation",
    "make_session_revision",
    "make_settlement_generation",
    "make_wire_model_id",
    "make_write_epoch_id",
    "validate_message_id",
]
