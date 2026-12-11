"""Unit contract tests for controlled model-selection isolation."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.e2e.chat.model_selection_parallel import (
    BarrierState,
    ControlledModelSelectionArtifact,
    ModelSelectionCase,
    ModelSelectionParticipant,
    TerminalResult,
    _barrier_root,
    resolve_controlled_execution_context,
    validate_controlled_artifact,
    validate_participant_set,
)


def _participant(case_id: ModelSelectionCase, suffix: str) -> ModelSelectionParticipant:
    return ModelSelectionParticipant(
        case_id=case_id,
        worker_id=f"gw{suffix}",
        provider_id=f"provider-{suffix}",
        account_username=f"account-{suffix}",
        expected_model=f"provider-{suffix}/mock",
    )


def test_controlled_context_accepts_only_exact_two_worker_load_topology() -> None:
    context = resolve_controlled_execution_context(
        requested_mode="controlled-xdist",
        declared_distribution="load",
        actual_distribution="load",
        worker_id="gw0",
        worker_count=2,
        xdist_arguments=["-n", "2", "--dist=load"],
    )

    assert (context.distribution, context.worker_count) == ("load", 2)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("requested_mode", "full-suite"),
        ("declared_distribution", "loadfile"),
        ("actual_distribution", "loadfile"),
        ("worker_id", "master"),
        ("worker_count", 4),
    ],
)
def test_controlled_context_rejects_each_topology_mutation(field: str, value: object) -> None:
    values: dict[str, object] = {
        "requested_mode": "controlled-xdist",
        "declared_distribution": "load",
        "actual_distribution": "load",
        "worker_id": "gw0",
        "worker_count": 2,
        "xdist_arguments": ["-n", "2", "--dist=load"],
    }
    values[field] = value

    with pytest.raises(AssertionError):
        resolve_controlled_execution_context(**values)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "xdist_arguments",
    [
        ["-n", "3", "--dist=load"],
        ["--dist=load"],
        ["-n", "2"],
    ],
)
def test_controlled_context_rejects_each_xdist_argument_mutation(xdist_arguments: list[str]) -> None:
    with pytest.raises(AssertionError):
        resolve_controlled_execution_context(
            requested_mode="controlled-xdist",
            declared_distribution="load",
            actual_distribution="load",
            worker_id="gw0",
            worker_count=2,
            xdist_arguments=xdist_arguments,
        )


def test_participant_set_accepts_fixed_two_distinct_participants() -> None:
    participants = [_participant(ModelSelectionCase.PRIMARY, "0"), _participant(ModelSelectionCase.PEER, "1")]

    assert frozenset(participant.case_id for participant in participants) == {
        ModelSelectionCase.PRIMARY,
        ModelSelectionCase.PEER,
    }
    validate_participant_set(participants)


@pytest.mark.parametrize("field_name", ["worker_id", "provider_id", "account_username", "expected_model"])
def test_participant_identity_mutation_is_rejected(field_name: str) -> None:
    first = _participant(ModelSelectionCase.PRIMARY, "0")
    second = _participant(ModelSelectionCase.PEER, "1").model_copy(update={field_name: getattr(first, field_name)})

    with pytest.raises(AssertionError, match=field_name):
        validate_participant_set([first, second])


def test_participant_set_mutation_is_rejected() -> None:
    with pytest.raises(AssertionError):
        validate_participant_set([_participant(ModelSelectionCase.PRIMARY, "0")])


def test_barrier_root_is_shared_across_worker_temp_directories(tmp_path: Path) -> None:
    session_root = tmp_path / "session"
    gw0_path = session_root / "popen-gw0/test-primary/fixture"
    gw1_path = session_root / "popen-gw1/test-peer/fixture"

    assert _barrier_root(gw0_path, "run-123") == session_root / "model-selection-isolation-run-123"
    assert _barrier_root(gw1_path, "run-123") == _barrier_root(gw0_path, "run-123")


def _passing_artifact() -> ControlledModelSelectionArtifact:
    return ControlledModelSelectionArtifact(
        controlled_run_identity="run-123",
        participant=_participant(ModelSelectionCase.PRIMARY, "0"),
        barrier=BarrierState.RELEASED,
        discovered_models=["provider-0/mock"],
        selected_model="provider-0/mock",
        result=TerminalResult.PASS,
    )


@pytest.mark.parametrize(
    ("field_name", "value"),
    [
        ("barrier", BarrierState.WAITING),
        ("result", TerminalResult.FAIL),
        ("discovered_models", []),
        ("selected_model", "other/mock"),
    ],
)
def test_controlled_artifact_mutation_is_rejected(field_name: str, value: object) -> None:
    artifact = _passing_artifact().model_copy(update={field_name: value})

    with pytest.raises(AssertionError):
        validate_controlled_artifact(artifact)
