"""Independent contract tests for bounded local-password login admission."""

from __future__ import annotations

import asyncio

import pytest

from filomesa.domain.services.login_admission import LoginAttemptCompletion, LoginAttemptOutcome
from filomesa.infrastructure.security.login_admission import InProcessLoginAdmission


@pytest.mark.parametrize(
    ("failure_count", "expected_seconds"),
    [
        (1, 0),
        (5, 0),
        (6, 1),
        (7, 2),
        (8, 4),
        (9, 8),
        (10, 16),
        (11, 32),
        (12, 64),
        (13, 128),
        (14, 256),
        (15, 512),
        (16, 900),
        (20, 900),
    ],
)
def test_failure_schedule_matches_literal_policy(failure_count: int, expected_seconds: int) -> None:
    now = [100.0]
    admission = InProcessLoginAdmission(clock=lambda: now[0], retention_seconds=100_000)
    for completed_failures in range(failure_count):
        reservation = admission.reserve(" Alice ").reservation
        assert reservation is not None
        admission.complete(
            LoginAttemptCompletion(reservation=reservation, outcome=LoginAttemptOutcome.CREDENTIAL_FAILURE)
        )
        if completed_failures >= 5 and completed_failures + 1 < failure_count:
            now[0] += 2 ** (completed_failures - 5)
    result = admission.reserve(" Alice ")
    if expected_seconds == 0:
        assert result.reservation is not None
        assert result.retry_after_seconds is None
    else:
        assert result.retry_after_seconds == expected_seconds
    if result.reservation is not None:
        admission.complete(
            LoginAttemptCompletion(reservation=result.reservation, outcome=LoginAttemptOutcome.ABANDONED)
        )


@pytest.mark.asyncio
async def test_same_name_has_one_active_reservation_but_other_names_run_in_parallel() -> None:
    admission = InProcessLoginAdmission()
    first = admission.reserve("Alice")
    competing = admission.reserve("Alice")
    other = admission.reserve("alice")

    assert first.reservation is not None
    assert competing.reservation is None
    assert competing.retry_after_seconds == 1
    assert other.reservation is not None

    admission.complete(LoginAttemptCompletion(reservation=first.reservation, outcome=LoginAttemptOutcome.ABANDONED))
    admission.complete(LoginAttemptCompletion(reservation=other.reservation, outcome=LoginAttemptOutcome.ABANDONED))
    assert admission.reserve("Alice").reservation is not None
    await asyncio.sleep(0)


def test_expiry_at_exact_retention_boundary_and_refusal_does_not_extend_retention() -> None:
    now = [0.0]
    admission = InProcessLoginAdmission(max_entries=1, retention_seconds=900, clock=lambda: now[0])
    reservation = admission.reserve("Alice").reservation
    assert reservation is not None
    admission.complete(LoginAttemptCompletion(reservation=reservation, outcome=LoginAttemptOutcome.CREDENTIAL_FAILURE))

    for _ in range(5):
        reservation = admission.reserve("Alice").reservation
        assert reservation is not None
        admission.complete(
            LoginAttemptCompletion(reservation=reservation, outcome=LoginAttemptOutcome.CREDENTIAL_FAILURE)
        )
    now[0] = 1.0
    retry = admission.reserve("Alice")
    assert retry.reservation is not None
    admission.complete(LoginAttemptCompletion(reservation=retry.reservation, outcome=LoginAttemptOutcome.ABANDONED))
    now[0] = 899.0
    assert admission.reserve("Bob").reservation is None
    now[0] = 900.0
    assert admission.reserve("Bob").reservation is not None


def test_success_resets_penalty_and_old_completion_cannot_change_new_reservation() -> None:
    now = [0.0]
    admission = InProcessLoginAdmission(clock=lambda: now[0])
    first = admission.reserve("Alice").reservation
    assert first is not None
    admission.complete(LoginAttemptCompletion(reservation=first, outcome=LoginAttemptOutcome.CREDENTIAL_FAILURE))

    # Failures one through five have no delay; a successful attempt clears the history.
    for _ in range(5):
        reservation = admission.reserve("Alice").reservation
        assert reservation is not None
        admission.complete(
            LoginAttemptCompletion(reservation=reservation, outcome=LoginAttemptOutcome.CREDENTIAL_FAILURE)
        )
    now[0] = 1.0
    sixth = admission.reserve("Alice").reservation
    assert sixth is not None
    admission.complete(LoginAttemptCompletion(reservation=sixth, outcome=LoginAttemptOutcome.SUCCESS))
    successful_next = admission.reserve("Alice").reservation
    assert successful_next is not None

    # A stale reservation identity must not release or mutate a later attempt.
    stale = first.model_copy(update={"nonce": "00000000-0000-4000-8000-000000000001"})
    admission.complete(LoginAttemptCompletion(reservation=stale, outcome=LoginAttemptOutcome.CREDENTIAL_FAILURE))
    assert admission.reserve("Alice").reservation is None
    admission.complete(LoginAttemptCompletion(reservation=successful_next, outcome=LoginAttemptOutcome.ABANDONED))


def test_capacity_refusal_preserves_active_name_without_admitting_untracked_name() -> None:
    admission = InProcessLoginAdmission(max_entries=1)
    alice = admission.reserve("Alice").reservation
    assert alice is not None

    refused = admission.reserve("Bob")
    assert refused.reservation is None
    assert refused.retry_after_seconds == 1
    assert admission.reserve("Alice").reservation is None

    admission.complete(LoginAttemptCompletion(reservation=alice, outcome=LoginAttemptOutcome.ABANDONED))
    alice_retry = admission.reserve("Alice")
    assert alice_retry.reservation is not None
    assert admission.reserve("Bob").reservation is None
