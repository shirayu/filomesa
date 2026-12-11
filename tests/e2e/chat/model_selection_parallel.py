"""Controlled xdist model-selection isolation fixture."""

from __future__ import annotations

import os
import time
from collections.abc import Collection
from enum import StrEnum
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect
from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.identifiers import ProviderId, WireModelId
from tests.e2e.auth_helpers import login_as_user
from tests.e2e.openai_mock_provider import E2EOpenAIProvider

BARRIER_TIMEOUT_SECONDS = 20.0
CONTROLLED_DISTRIBUTION = "load"
EXPECTED_PARTICIPANT_CASES = frozenset({"primary", "peer"})


class ModelSelectionCase(StrEnum):
    """The two and only two participants in the controlled run."""

    PRIMARY = "primary"
    PEER = "peer"


class BarrierState(StrEnum):
    """Observable lifecycle of the participant overlap barrier."""

    WAITING = "waiting"
    RELEASED = "released"


class TerminalResult(StrEnum):
    """Terminal result vocabulary for a controlled participant artifact."""

    FAIL = "fail"
    PASS = "pass"


class ControlledExecutionContext(BaseModel):
    """Pytest-owned topology proven before a participant starts browser work."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    distribution: str = Field(min_length=1)
    worker_count: int = Field(ge=1)


class XdistWorkerInput(BaseModel):
    """Controller-owned xdist topology handed to a worker process."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    mainargv: list[str] = Field(min_length=1)
    workercount: int = Field(ge=1)


class ModelSelectionParticipant(BaseModel):
    """Identity written by one participant before the barrier is released."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    case_id: ModelSelectionCase
    # lint: primitive-type-exempt - pytest xdist worker identity
    worker_id: str = Field(min_length=1)
    provider_id: ProviderId
    account_username: str = Field(min_length=1)
    expected_model: str = Field(min_length=1)


class ControlledModelResponse(BaseModel):
    """Validated model entry returned by the independent browser API oracle."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    id: WireModelId


class ControlledModelsResponse(BaseModel):
    """Validated model-list response observed independently of the selector UI."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    models: list[ControlledModelResponse]


class ControlledModelSelectionArtifact(BaseModel):
    """Small controlled-run artifact with no full-suite or checkout claims."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    controlled_run_identity: str = Field(min_length=1)
    participant: ModelSelectionParticipant
    barrier: BarrierState
    discovered_models: list[WireModelId] = Field(default_factory=list)
    selected_model: str | None = None
    result: TerminalResult


def resolve_controlled_execution_context(
    *,
    requested_mode: str | None,
    declared_distribution: str | None,
    actual_distribution: str | None,
    # lint: primitive-type-exempt - pytest xdist worker identity
    worker_id: str,
    worker_count: int | str | None,
    xdist_arguments: Collection[str] | None = None,
) -> ControlledExecutionContext:
    """Reject every topology except the explicitly controlled xdist run."""
    if requested_mode != "controlled-xdist":
        raise AssertionError("model-selection requires controlled-xdist execution mode")
    if declared_distribution != CONTROLLED_DISTRIBUTION:
        raise AssertionError("model-selection requires declared distribution load")
    if actual_distribution != CONTROLLED_DISTRIBUTION:
        raise AssertionError("model-selection requires actual pytest distribution load")
    if worker_id == "master":
        raise AssertionError("controlled model-selection requires pytest-xdist")
    if not isinstance(worker_count, int) or isinstance(worker_count, bool) or worker_count != 2:
        raise AssertionError("controlled model-selection requires exactly two workers")
    if xdist_arguments is not None:
        arguments = list(xdist_arguments)
        if "-n" not in arguments or arguments[arguments.index("-n") + 1 : arguments.index("-n") + 2] != ["2"]:
            raise AssertionError("controlled model-selection requires the exact -n 2 xdist argument")
        if "--dist=load" not in arguments:
            raise AssertionError("controlled model-selection requires the exact --dist=load xdist argument")
    return ControlledExecutionContext(distribution=CONTROLLED_DISTRIBUTION, worker_count=worker_count)


def resolve_pytest_execution_context(
    request: pytest.FixtureRequest,
    # lint: primitive-type-exempt - pytest xdist worker identity
    worker_id: str,
) -> ControlledExecutionContext:
    """Read actual xdist options from pytest and compare them with the explicit run contract."""
    worker_input = XdistWorkerInput.model_validate(getattr(request.config, "workerinput", None))
    actual_arguments = worker_input.mainargv
    actual_distribution = next(
        (argument.removeprefix("--dist=") for argument in actual_arguments if argument.startswith("--dist=")),
        None,
    )
    return resolve_controlled_execution_context(
        requested_mode=os.environ.get("MODEL_SELECTION_EXECUTION_MODE"),
        declared_distribution=os.environ.get("MODEL_SELECTION_DISTRIBUTION"),
        actual_distribution=actual_distribution,
        worker_id=worker_id,
        worker_count=worker_input.workercount,
        xdist_arguments=actual_arguments,
    )


def validate_participant_set(participants: Collection[ModelSelectionParticipant]) -> None:
    """Require the fixed participant set and pairwise-distinct isolation identities."""
    participant_list = list(participants)
    if frozenset(participant.case_id.value for participant in participant_list) != EXPECTED_PARTICIPANT_CASES:
        raise AssertionError("controlled barrier participant set is not exactly primary and peer")
    if len(participant_list) != len(EXPECTED_PARTICIPANT_CASES):
        raise AssertionError("controlled barrier has duplicate participants")
    for field_name in ("worker_id", "provider_id", "account_username", "expected_model"):
        if len({getattr(participant, field_name) for participant in participant_list}) != len(participant_list):
            raise AssertionError(f"controlled participants are not distinct for {field_name}")


def validate_controlled_artifact(artifact: ControlledModelSelectionArtifact) -> None:
    """Validate the terminal proof fields against the participant's independent identity."""
    if artifact.barrier is not BarrierState.RELEASED:
        raise AssertionError("controlled model-selection barrier was not released")
    if artifact.result is not TerminalResult.PASS:
        raise AssertionError("controlled model-selection result is not pass")
    if artifact.participant.expected_model not in artifact.discovered_models:
        raise AssertionError("controlled model-selection API response omitted the expected model")
    if artifact.selected_model != artifact.participant.expected_model:
        raise AssertionError("selected model does not match the participant's expected model")


def _safe_filename_token(value: str) -> str:
    return "".join(character if character.isalnum() or character in "-_" else "-" for character in value)


def _run_id() -> str:
    controlled_run_identity = os.environ.get("MODEL_SELECTION_RUN_ID") or os.environ.get("PYTEST_XDIST_TESTRUNUID")
    if not controlled_run_identity:
        raise AssertionError("controlled model-selection run identity is missing")
    return controlled_run_identity


def _write_json_atomic(path: Path, payload: BaseModel) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(f"{path.name}.tmp")
    temporary_path.write_text(payload.model_dump_json(indent=2) + "\n", encoding="utf-8")
    os.replace(temporary_path, path)


def _barrier_root(tmp_path: Path, controlled_run_identity: str | None = None) -> Path:
    effective_controlled_run_identity = controlled_run_identity or os.environ.get("PYTEST_XDIST_TESTRUNUID")
    if not effective_controlled_run_identity:
        raise AssertionError("controlled model-selection barrier run identity is missing")
    worker_parent = next(
        (parent for parent in tmp_path.parents if parent.name.startswith("popen-gw")),
        None,
    )
    shared_root = worker_parent.parent if worker_parent is not None else tmp_path.parents[1]
    return shared_root / f"model-selection-isolation-{_safe_filename_token(effective_controlled_run_identity)}"


def _write_participant(root: Path, participant: ModelSelectionParticipant) -> None:
    _write_json_atomic(root / f"{participant.case_id.value}.json", participant)


def _wait_for_parallel_peers(root: Path, participant: ModelSelectionParticipant) -> None:
    root.mkdir(parents=True, exist_ok=True)
    _write_participant(root, participant)
    peer_paths = [root / f"{case_id}.json" for case_id in sorted(EXPECTED_PARTICIPANT_CASES)]
    deadline = time.monotonic() + BARRIER_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if all(path.is_file() for path in peer_paths):
            break
        time.sleep(0.05)
    else:
        missing = [path.name for path in peer_paths if not path.is_file()]
        raise AssertionError(f"controlled model-selection barrier timed out; missing participants: {missing}")
    participants = [
        ModelSelectionParticipant.model_validate_json(path.read_text(encoding="utf-8")) for path in peer_paths
    ]
    validate_participant_set(participants)


def run_model_selection_case(
    *,
    case_id: ModelSelectionCase,
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
    request: pytest.FixtureRequest,
    # lint: primitive-type-exempt - pytest xdist worker isolation key
    worker_id: str,
    tmp_path: Path,
) -> ControlledModelSelectionArtifact:
    """Run one fixed participant and validate its terminal controlled result."""
    context = resolve_pytest_execution_context(request, worker_id)
    controlled_run_identity = _run_id()
    participant = ModelSelectionParticipant(
        case_id=case_id,
        worker_id=worker_id,
        provider_id=configured_e2e_openai_provider.provider_id,
        account_username=worker_test_user_credentials.get("username", ""),
        expected_model=configured_e2e_openai_provider.wire_model_id,
    )
    artifact = ControlledModelSelectionArtifact(
        controlled_run_identity=controlled_run_identity,
        participant=participant,
        barrier=BarrierState.WAITING,
        result=TerminalResult.FAIL,
    )
    if context.worker_count != 2 or context.distribution != CONTROLLED_DISTRIBUTION:
        raise AssertionError("controlled model-selection topology changed before barrier release")
    _wait_for_parallel_peers(_barrier_root(tmp_path, controlled_run_identity), participant)
    artifact = artifact.model_copy(update={"barrier": BarrierState.RELEASED})
    login_as_user(page, frontend_url, worker_test_user_credentials)
    models_response = page.request.get(f"{frontend_url}/api/models", timeout=10_000)
    if not models_response.ok:
        raise AssertionError(f"controlled model-list request failed with status {models_response.status}")
    discovered_models = [model.id for model in ControlledModelsResponse.model_validate(models_response.json()).models]
    artifact = artifact.model_copy(update={"discovered_models": discovered_models})
    page.goto(f"{frontend_url}/chat?model={participant.expected_model}")
    model_trigger = page.get_by_test_id("model-select-trigger")
    expect(model_trigger).to_contain_text(participant.expected_model, timeout=10_000)
    selected_model = model_trigger.inner_text()
    if selected_model != participant.expected_model:
        raise AssertionError(f"selected model {selected_model!r} did not match {participant.expected_model!r}")
    artifact = artifact.model_copy(update={"selected_model": selected_model, "result": TerminalResult.PASS})
    validate_controlled_artifact(artifact)
    return artifact
