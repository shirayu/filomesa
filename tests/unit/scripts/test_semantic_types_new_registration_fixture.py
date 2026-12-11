from pathlib import Path

from scripts.packages.semantic_types.backend_scanner import check_backend
from scripts.packages.semantic_types.policy import load_policy

NEW_REGISTRATION_POLICY_FIXTURE = Path("tests/fixtures/semantic_types/new_registration_policy.json")


def test_backend_checker_enforces_new_registration_fixture_contract(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "domain"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        """
from filomesa.domain.value_objects.identifiers import (
    DurationMilliseconds,
    DurationSeconds,
    EpochTokenDigest,
    ReleaseGeneration,
    TransitionGeneration,
    WorkflowInteractionId,
    WorkflowRunId,
    WorkflowStepId,
)

def invalid(
    run_id: str,
    step_id: str,
    interaction_id: str,
    record_older_than_seconds: int,
    session_expire_seconds: int,
    time_to_first_token_ms: int,
    minimum_retry_after_ms: int,
    timeout_ms: int,
    loading_elapsed_ms: int,
    release_generation: int,
    transition_generation: int,
    token_digest: str,
) -> None: ...

def valid(
    run_id: WorkflowRunId,
    step_id: WorkflowStepId,
    interaction_id: WorkflowInteractionId,
    record_older_than_seconds: DurationSeconds,
    session_expire_seconds: DurationSeconds,
    time_to_first_token_ms: DurationMilliseconds,
    minimum_retry_after_ms: DurationMilliseconds,
    timeout_ms: DurationMilliseconds,
    loading_elapsed_ms: DurationMilliseconds,
    release_generation: ReleaseGeneration,
    transition_generation: TransitionGeneration,
    token_digest: EpochTokenDigest,
) -> None: ...

def control(unrelated_seconds: int, deadline_ms: int) -> None: ...
""",
        encoding="utf-8",
    )

    issues = check_backend(tmp_path, load_policy(NEW_REGISTRATION_POLICY_FIXTURE))

    assert [issue.split(": ", maxsplit=1)[1] for issue in issues] == [
        'SEMTYP002 identifier "run_id" must use WorkflowRunId, not str',
        'SEMTYP002 identifier "step_id" must use WorkflowStepId, not str',
        'SEMTYP002 identifier "interaction_id" must use WorkflowInteractionId, not str',
        'SEMTYP002 identifier "record_older_than_seconds" must use DurationSeconds, not int',
        'SEMTYP002 identifier "session_expire_seconds" must use DurationSeconds, not int',
        'SEMTYP002 identifier "time_to_first_token_ms" must use DurationMilliseconds, not int',
        'SEMTYP002 identifier "minimum_retry_after_ms" must use DurationMilliseconds, not int',
        'SEMTYP002 identifier "timeout_ms" must use DurationMilliseconds, not int',
        'SEMTYP002 identifier "loading_elapsed_ms" must use DurationMilliseconds, not int',
        'SEMTYP002 identifier "release_generation" must use ReleaseGeneration, not int',
        'SEMTYP002 identifier "transition_generation" must use TransitionGeneration, not int',
        'SEMTYP002 identifier "token_digest" must use EpochTokenDigest, not str',
    ]
