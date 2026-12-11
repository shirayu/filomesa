"""Current-target verification contract tests.

Each helper compares a database read-back against a fixed contract tuple. The
expected tuples are written literally here instead of being imported from the
module under test, so a production change to the contract fails these tests.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.migration_table_permissions import table_permission_issues
from filomesa.infrastructure.database.migration_target_verification import (
    _data_readiness_issues,
    _function_issues,
    _operator_password_reset_issues,
    _role_issues,
    _schema_and_trigger_issues,
    acquire_migration_lock,
    assert_version_table_contract,
)

_TARGET_REVISION = "f2a6c9d1e4b7"
_SESSION_USER = "filomesa_provisioning"

# Independently maintained expectations for the read-backs under test.
_VALID_VERSION_ROW = (_TARGET_REVISION, True, False, True)
_VALID_FUNCTION_GRANTS = (True, True, True, True, False, False)
_VALID_RESET_FUNCTION_STATE = (True, True, True, True, False, False, True)
_VALID_ROLE_STATE = (True, True, True, True, True)
_VALID_TABLE_GRANTS = (True, True, True, True)

_FUNCTION_GRANT_ISSUE = "required database function grants do not match the current contract"
_RESET_FUNCTION_ISSUE = "operator password reset function attributes or grants do not match the current contract"
_ROLE_ISSUE = "required database capability role attributes are invalid"
_TABLE_GRANT_ISSUE = "required database table grants do not match the current contract"
_EPOCH_ISSUE = "expected exactly one active runtime-write epoch"
_ADMIN_ISSUE = "expected at least one active administrator"


@pytest.mark.parametrize("lock_result", [False, None], ids=["not-acquired", "null-result"])
def test_acquire_migration_lock_rejects_any_result_other_than_true(lock_result: object) -> None:
    connection = MagicMock()
    connection.scalar.return_value = lock_result

    with pytest.raises(AppException) as exc_info:
        acquire_migration_lock(connection)

    assert exc_info.value.error_code is DatabaseErrorCode.MIGRATION_LOCK_UNAVAILABLE


@pytest.mark.parametrize(
    ("message", "expected_issue"),
    [
        pytest.param("protected trigger catalog drift", "protected trigger catalog drift", id="message"),
        pytest.param(None, DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED.value, id="error-code-fallback"),
    ],
)
def test_schema_and_trigger_issues_reports_protected_trigger_catalog_errors(
    message: str | None,
    expected_issue: str,
) -> None:
    connection = MagicMock()
    trigger_error = AppException(DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED, message)

    with (
        patch(
            "filomesa.infrastructure.database.migration_target_verification.verify_schema",
            return_value=MagicMock(has_drift=False),
        ),
        patch(
            "filomesa.infrastructure.database.migration_target_verification.assert_protected_trigger_catalog",
            side_effect=trigger_error,
        ),
    ):
        assert _schema_and_trigger_issues(connection) == (expected_issue,)


def _mutations(valid: tuple[object, ...]) -> list[tuple[int, tuple[object, ...]]]:
    """Yield each single-position corruption of a valid contract tuple."""
    corrupted: list[tuple[int, tuple[object, ...]]] = []
    for index, value in enumerate(valid):
        replacement = not value if isinstance(value, bool) else None
        corrupted.append((index, (*valid[:index], replacement, *valid[index + 1 :])))
    return corrupted


class _RowResult:
    def __init__(self, row: Sequence[Any]) -> None:
        self._row = tuple(row)

    def one(self) -> tuple[Any, ...]:
        return self._row

    def one_or_none(self) -> tuple[Any, ...]:
        return self._row


def _connection_returning(*results: Sequence[Any]) -> MagicMock:
    """Build a connection whose execute() replays the given rows in order."""
    connection = MagicMock()
    connection.execute.side_effect = [_RowResult(result) for result in results]
    return connection


class TestAssertVersionTableContract:
    def test_accepts_the_contract_read_back(self) -> None:
        connection = _connection_returning(_VALID_VERSION_ROW)

        with patch(
            "filomesa.infrastructure.database.migration_target_verification.require_provisioning_authority",
            return_value=_SESSION_USER,
        ):
            assert_version_table_contract(connection, target_revision=_TARGET_REVISION)

    @pytest.mark.parametrize(
        ("position", "row"),
        [pytest.param(position, row, id=f"position-{position}") for position, row in _mutations(_VALID_VERSION_ROW)],
    )
    def test_rejects_any_single_deviation(self, position: int, row: tuple[object, ...]) -> None:
        connection = _connection_returning(row)

        with (
            patch(
                "filomesa.infrastructure.database.migration_target_verification.require_provisioning_authority",
                return_value=_SESSION_USER,
            ),
            pytest.raises(AppException) as exc_info,
        ):
            assert_version_table_contract(connection, target_revision=_TARGET_REVISION)

        assert exc_info.value.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED

    def test_rejects_a_version_row_from_a_different_revision(self) -> None:
        connection = _connection_returning(("20260801_0001", True, False, True))

        with (
            patch(
                "filomesa.infrastructure.database.migration_target_verification.require_provisioning_authority",
                return_value=_SESSION_USER,
            ),
            pytest.raises(AppException) as exc_info,
        ):
            assert_version_table_contract(connection, target_revision=_TARGET_REVISION)

        assert exc_info.value.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED


class TestFunctionIssues:
    @staticmethod
    def _present_functions(count: int = 4) -> list[tuple[str, bool]]:
        return [(f"function_{index}", True) for index in range(count)]

    def test_reports_no_issue_when_grants_match(self) -> None:
        connection = MagicMock()
        connection.execute.side_effect = [
            self._present_functions(),
            _RowResult(_VALID_FUNCTION_GRANTS),
        ]

        assert _function_issues(connection) == ()

    @pytest.mark.parametrize(
        ("position", "grants"),
        [
            pytest.param(position, grants, id=f"position-{position}")
            for position, grants in _mutations(_VALID_FUNCTION_GRANTS)
        ],
    )
    def test_reports_an_issue_for_any_single_grant_deviation(
        self,
        position: int,
        grants: tuple[object, ...],
    ) -> None:
        connection = MagicMock()
        connection.execute.side_effect = [self._present_functions(), _RowResult(grants)]

        assert _function_issues(connection) == (_FUNCTION_GRANT_ISSUE,)

    def test_reports_missing_functions_without_reading_grants(self) -> None:
        connection = MagicMock()
        connection.execute.side_effect = [[("enforce_runtime_write_epoch", False)]]

        issues = _function_issues(connection)

        assert len(issues) == 1
        assert "missing required functions" in issues[0]
        assert "enforce_runtime_write_epoch" in issues[0]
        # A missing function short-circuits before the grant read-back.
        assert connection.execute.call_count == 1


class TestOperatorPasswordResetIssues:
    def test_reports_no_issue_when_function_contract_matches(self) -> None:
        connection = _connection_returning(_VALID_RESET_FUNCTION_STATE)

        assert _operator_password_reset_issues(connection) == ()

    @pytest.mark.parametrize(
        ("position", "state"),
        [
            pytest.param(position, state, id=f"position-{position}")
            for position, state in _mutations(_VALID_RESET_FUNCTION_STATE)
        ],
    )
    def test_reports_an_issue_for_any_single_deviation(self, position: int, state: tuple[object, ...]) -> None:
        connection = _connection_returning(state)

        assert _operator_password_reset_issues(connection) == (_RESET_FUNCTION_ISSUE,)

    def test_reports_an_issue_when_the_function_is_missing(self) -> None:
        connection = MagicMock()
        connection.execute.return_value.one_or_none.return_value = None

        assert _operator_password_reset_issues(connection) == (_RESET_FUNCTION_ISSUE,)


class TestDataReadinessIssues:
    @pytest.mark.parametrize(
        ("row_counts", "expected"),
        [
            pytest.param((1, 1), (), id="one-epoch-one-admin"),
            pytest.param((0, 1), (_EPOCH_ISSUE,), id="no-active-epoch"),
            pytest.param((2, 1), (_EPOCH_ISSUE,), id="two-active-epochs"),
            pytest.param((1, 0), (_ADMIN_ISSUE,), id="no-active-admin"),
            pytest.param((0, 0), (_EPOCH_ISSUE, _ADMIN_ISSUE), id="both-invalid-keeps-order"),
            pytest.param((1, 5), (), id="several-admins-are-allowed"),
        ],
    )
    def test_reports_each_readiness_deviation(
        self,
        row_counts: tuple[int, int],
        expected: tuple[str, ...],
    ) -> None:
        connection = _connection_returning(row_counts)

        assert _data_readiness_issues(connection, table_presence=(True, True)) == expected

    @pytest.mark.parametrize(
        "table_presence",
        [
            pytest.param((False, True), id="epochs-table-missing"),
            pytest.param((True, False), id="users-table-missing"),
            pytest.param((False, False), id="both-tables-missing"),
        ],
    )
    def test_skips_the_read_when_a_required_table_is_absent(self, table_presence: tuple[bool, bool]) -> None:
        connection = MagicMock()

        assert _data_readiness_issues(connection, table_presence=table_presence) == ()
        connection.execute.assert_not_called()


class TestRoleIssues:
    def test_reports_no_issue_when_role_attributes_match(self) -> None:
        connection = _connection_returning(_VALID_ROLE_STATE)

        assert _role_issues(connection) == ()

    @pytest.mark.parametrize(
        ("position", "role_state"),
        [pytest.param(position, state, id=f"position-{position}") for position, state in _mutations(_VALID_ROLE_STATE)],
    )
    def test_reports_an_issue_for_any_single_attribute_deviation(
        self,
        position: int,
        role_state: tuple[object, ...],
    ) -> None:
        connection = _connection_returning(role_state)

        assert _role_issues(connection) == (_ROLE_ISSUE,)


class TestTablePermissionIssues:
    def test_reports_no_issue_when_grants_match(self) -> None:
        connection = _connection_returning(_VALID_TABLE_GRANTS)

        assert table_permission_issues(connection, table_presence=(True, True)) == ()

    @pytest.mark.parametrize(
        ("position", "grants"),
        [
            pytest.param(position, grants, id=f"position-{position}")
            for position, grants in _mutations(_VALID_TABLE_GRANTS)
        ],
    )
    def test_reports_an_issue_for_any_single_grant_deviation(
        self,
        position: int,
        grants: tuple[object, ...],
    ) -> None:
        connection = _connection_returning(grants)

        assert table_permission_issues(connection, table_presence=(True, True)) == (_TABLE_GRANT_ISSUE,)

    @pytest.mark.parametrize(
        "table_presence",
        [
            pytest.param((False, True), id="epochs-table-missing"),
            pytest.param((True, False), id="users-table-missing"),
        ],
    )
    def test_skips_the_read_when_a_required_table_is_absent(self, table_presence: tuple[bool, bool]) -> None:
        connection = MagicMock()

        assert table_permission_issues(connection, table_presence=table_presence) == ()
        connection.execute.assert_not_called()
