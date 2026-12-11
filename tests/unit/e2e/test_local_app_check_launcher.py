"""Tests for isolated launcher helpers."""

# pyright: reportMissingImports=false
# pyright: reportUnknownVariableType=false
# pyright: reportUnknownMemberType=false
# pyright: reportUnknownArgumentType=false
# pyright: reportUnknownParameterType=false
# pyright: reportUnknownLambdaType=false

import uuid
from pathlib import Path

import driver
import launcher
import pytest
from contract import CleanupStatus, DatabaseCleanupStatus, FakeScenario, RunUserRole, StorageCleanupStatus, UpstreamMode
from launcher import (
    PortConflictError,
    RunArtifact,
    _cleanup_run_user,
    _final_exit_code,
    _log_reports_port_conflict,
    _start_fake_services_with_retries,
    retry_storage_cleanup,
)


def test_private_allocator_avoids_shared_development_ports() -> None:
    ports = launcher.allocate_private_ports()

    assert len(set(ports)) == 3
    assert 25070 not in ports
    assert 25071 not in ports


def test_driver_default_credentials_use_manual_ui_check_user() -> None:
    assert driver.DEFAULT_CREDENTIALS_PATH == "/home/appuser/.local/state/filomesa/manual-ui-check-user.json"


def test_real_mode_requires_explicit_credentials(tmp_path: Path) -> None:
    script = tmp_path / "check.jsonl"
    script.write_text('{"op":"nav","path":"/"}\n', encoding="utf-8")

    with pytest.raises(ValueError, match="real mode requires --credentials"):
        launcher.run(script, mode=UpstreamMode.REAL)


def test_fake_service_start_retries_port_conflicts_only(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls = 0

    def start_services(*args: object) -> tuple[list[object], tuple[int, int, int]]:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise PortConflictError("port conflict")
        return [], (40100, 40101, 40102)

    monkeypatch.setattr(launcher, "_start_fake_services", start_services)

    processes, ports = _start_fake_services_with_retries(tmp_path, {}, FakeScenario.NORMAL, "run-1", 2)

    assert processes == []
    assert ports == (40100, 40101, 40102)
    assert calls == 3


def test_fake_service_start_does_not_retry_non_port_failures(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls = 0

    def start_services(*args: object) -> tuple[list[object], tuple[int, int, int]]:
        nonlocal calls
        calls += 1
        raise RuntimeError("backend configuration failed")

    monkeypatch.setattr(launcher, "_start_fake_services", start_services)

    with pytest.raises(RuntimeError, match="backend configuration"):
        _start_fake_services_with_retries(tmp_path, {}, FakeScenario.NORMAL, "run-1", 3)

    assert calls == 1


@pytest.mark.parametrize("message", ["Address already in use", "Port 40100 is already in use", "EADDRINUSE"])
def test_port_conflict_log_detection(tmp_path: Path, message: str) -> None:
    log_path = tmp_path / "service.log"
    log_path.write_text(message, encoding="utf-8")

    assert _log_reports_port_conflict(log_path)


def test_non_port_startup_log_is_not_classified_as_port_conflict(tmp_path: Path) -> None:
    log_path = tmp_path / "service.log"
    log_path.write_text("invalid backend configuration", encoding="utf-8")

    assert not _log_reports_port_conflict(log_path)


def _artifact(tmp_path: Path, *, cleanup_status: CleanupStatus = CleanupStatus.PENDING) -> RunArtifact:
    return RunArtifact(
        run_id="run-1",
        mode=UpstreamMode.FAKE,
        scenario=FakeScenario.NORMAL,
        run_user_role=RunUserRole.USER,
        run_directory=tmp_path,
        backend_port=40100,
        frontend_port=40101,
        user_id=str(uuid.uuid4()),
        cleanup_status=cleanup_status,
    )


def test_cleanup_records_db_failure_without_claiming_db_deleted(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    async def fail_db(*args: object) -> DatabaseCleanupStatus:
        raise RuntimeError("database unavailable")

    def unexpected_storage(*args: object) -> None:
        raise AssertionError("storage cleanup must not run after DB failure")

    monkeypatch.setattr(launcher, "_delete_run_user", fail_db)
    monkeypatch.setattr(launcher, "_delete_run_user_storage", unexpected_storage)

    result = _cleanup_run_user(_artifact(tmp_path), "db-url", str(uuid.uuid4()))

    assert result.database_cleanup_status is DatabaseCleanupStatus.FAILED
    assert result.storage_cleanup_status is StorageCleanupStatus.NOT_ATTEMPTED
    assert result.cleanup_status is CleanupStatus.DB_FAILED


def test_cleanup_records_storage_pending_after_committed_db_delete(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    async def delete_db(*args: object) -> DatabaseCleanupStatus:
        return DatabaseCleanupStatus.DELETED

    def fail_storage(*args: object) -> None:
        raise RuntimeError("storage unavailable")

    monkeypatch.setattr(launcher, "_delete_run_user", delete_db)
    monkeypatch.setattr(launcher, "_delete_run_user_storage", fail_storage)

    result = _cleanup_run_user(_artifact(tmp_path), "db-url", str(uuid.uuid4()))

    assert result.database_cleanup_status is DatabaseCleanupStatus.DELETED
    assert result.storage_cleanup_status is StorageCleanupStatus.FAILED
    assert result.cleanup_status is CleanupStatus.STORAGE_PENDING


def test_retry_storage_cleanup_does_not_repeat_database_cleanup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    artifact = _artifact(tmp_path, cleanup_status=CleanupStatus.STORAGE_PENDING).model_copy(
        update={
            "database_cleanup_status": DatabaseCleanupStatus.DELETED,
            "storage_cleanup_status": StorageCleanupStatus.FAILED,
        }
    )
    receipt = tmp_path / "run.json"
    receipt.write_text(artifact.model_dump_json(indent=2), encoding="utf-8")
    storage_calls: list[tuple[str, str]] = []

    def retry_storage(database_url: str, user_id: str) -> None:
        storage_calls.append((database_url, user_id))

    monkeypatch.setattr(launcher, "_delete_run_user_storage", retry_storage)
    monkeypatch.setattr(
        launcher,
        "_delete_run_user",
        lambda *args: (_ for _ in ()).throw(AssertionError("retry must not delete the database user")),
    )

    assert retry_storage_cleanup(receipt, database_url="db-url") == 0

    updated = RunArtifact.model_validate_json(receipt.read_text(encoding="utf-8"))
    assert storage_calls == [("db-url", artifact.user_id or "")]
    assert updated.cleanup_status is CleanupStatus.DELETED
    assert updated.database_cleanup_status is DatabaseCleanupStatus.DELETED
    assert updated.storage_cleanup_status is StorageCleanupStatus.DELETED


def test_final_exit_code_preserves_success_and_defaults_missing_result_to_failure(tmp_path: Path) -> None:
    assert _final_exit_code(_artifact(tmp_path).model_copy(update={"exit_code": 0})) == 0
    assert _final_exit_code(_artifact(tmp_path)) == 1
