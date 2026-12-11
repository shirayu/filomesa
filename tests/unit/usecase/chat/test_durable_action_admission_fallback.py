"""Additional focused coverage split from the sibling contract test module."""

import uuid

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeSelectionKind
from filomesa.domain.value_objects.identifiers import MessageId
from filomesa.usecase.chat.durable_action_admission import admit_durable_action
from tests.durable_action_proof_matrix import BINDING_RETRY_MUTATION_FIELDS
from tests.factories import (
    make_session_revision,
)
from tests.unit.usecase.chat.test_durable_action_admission import (
    _admission_snapshot,
    _admit_send_fixture,
    _mutated_retry,
    _send_fixture,
)


@pytest.mark.asyncio
@pytest.mark.parametrize("field", BINDING_RETRY_MUTATION_FIELDS)
async def test_correlation_retry_rejects_each_owned_binding_field_mutation(field: str) -> None:
    fixture = await _send_fixture()
    original = await _admit_send_fixture(fixture)
    before = await _admission_snapshot(fixture.uow, fixture.session_id)
    mutation = _mutated_retry(field, fixture)

    with pytest.raises(AppException):
        await _admit_send_fixture(
            fixture,
            action_id=uuid.uuid4(),
            request_correlation_id=mutation.request_correlation_id,
            session_id=mutation.session_id,
            user_id=mutation.user_id,
            target=mutation.target,
            base_revision=mutation.base_revision,
            opened_revision=mutation.opened_revision,
            fallback_selection_kind=mutation.fallback_selection_kind,
            fallback_message_id=mutation.fallback_message_id,
        )

    durable = fixture.uow.durable_action
    assert tuple(durable.actions.values()) == (original,)
    assert await _admission_snapshot(fixture.uow, fixture.session_id) == before


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("selection_kind", "fallback_message_id", "message"),
    [
        (RuntimeSelectionKind.EMPTY, None, "empty fallback requires an empty graph"),
        (RuntimeSelectionKind.SELECTED_LEAF, None, "selected fallback requires a message"),
        (RuntimeSelectionKind.SELECTED_LEAF, uuid.uuid4(), "fallback message does not exist"),
    ],
)
async def test_admission_rejects_invalid_fallback_selection(
    selection_kind: RuntimeSelectionKind,
    fallback_message_id: MessageId | None,
    message: str,
) -> None:
    fixture = await _send_fixture()
    before = await _admission_snapshot(fixture.uow, fixture.session_id)

    with pytest.raises(AppException, match=message):
        await admit_durable_action(
            uow=fixture.uow,
            action_id=uuid.uuid4(),
            request_correlation_id=fixture.correlation_id,
            session_id=fixture.session_id,
            user_id=fixture.user_id,
            target=fixture.target,
            base_revision=make_session_revision(1),
            opened_revision=make_session_revision(2),
            fallback_selection_kind=selection_kind,
            fallback_message_id=fallback_message_id,
        )

    assert await _admission_snapshot(fixture.uow, fixture.session_id) == before
