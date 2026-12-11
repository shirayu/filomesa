"""Oracle-backed checks for forward-only cutover transitions."""

from pathlib import Path

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand, CutoverState
from filomesa.usecase.runtime_cutover import advance_cutover
from tests.factories import make_release_generation
from tests.unit.usecase.cutover_fixture_loader import load_cutover_rows

CUTOVER_MANIFEST = Path("tests/fixtures/chat_runtime/cutover/manifest.json")


def _accepted_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    rows.extend(row for row in load_cutover_rows(CUTOVER_MANIFEST) if row["result"] == "accepted")
    return rows


@pytest.mark.parametrize("row", _accepted_rows(), ids=lambda row: str(row["row_id"]))
def test_acceptance_oracle_transition(row: dict[str, object]) -> None:
    release_generation = make_release_generation(row["release_generation"])

    result = advance_cutover(
        state=CutoverState(str(row["state"])),
        command=CutoverCommand(str(row["command"])),
        transition_generation=1,
        release_generation=release_generation,
    )

    assert result.next_state == CutoverState(str(row["next_state"]))
    assert result.next_transition_generation == 2
    expected_release = release_generation + (1 if row["command"] == "record-forward-fix" else 0)
    assert result.next_release_generation == expected_release


def test_rejects_out_of_order_command_without_state_change() -> None:
    with pytest.raises(AppException):
        advance_cutover(
            state=CutoverState.PLANNED,
            command=CutoverCommand.MIGRATE,
            transition_generation=1,
            release_generation=make_release_generation(),
        )
