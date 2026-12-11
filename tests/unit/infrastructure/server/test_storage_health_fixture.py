"""Regression tests for lifecycle fixture patch isolation."""

from pathlib import Path

import pytest

pytest_plugins = ("pytester",)


def test_storage_health_patch_does_not_escape_server_fixture(pytester: pytest.Pytester) -> None:
    """A test-local patch must not leak past the server fixture teardown."""
    project_root = Path(__file__).resolve().parents[4]
    server_contract_test = project_root / "tests/unit/infrastructure/server/test_startup_diagnostics_contract.py"
    storage_test = project_root / "tests/unit/infrastructure/storage/test_s3_storage.py"
    result = pytester.runpytest_subprocess(
        "-q",
        "-n",
        "0",
        f"{server_contract_test}::test_storage_probe_reports_unhealthy_storage",
        f"{storage_test}::TestS3StorageServiceCheckHealth::test_check_health_returns_true_when_head_bucket_succeeds",
        f"{storage_test}::TestS3StorageServiceCheckHealth::"
        "test_check_health_returns_false_without_logging_raw_exception",
    )

    result.assert_outcomes(passed=3)
