"""Contract tests for retained-database runtime write epoch recovery."""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.bootstrap import runtime_epoch_recovery as recovery_module
from filomesa.infrastructure.bootstrap.runtime_epoch_recovery import (
    RuntimeEpochRecoveryOutcome,
    read_retained_active_epoch,
    recover_runtime_epoch_token,
)
from filomesa.infrastructure.database.runtime_write_epoch_readiness import ActiveRuntimeWriteEpoch

# Fixed tokens and their SHA-256 digests, computed outside the code under test.
ACTIVE_TOKEN = "retained-active-epoch-token-00000000000000000000"
ACTIVE_DIGEST = "975e015de9ba8f5edca55245464a63eb3e788962254ee9f8da24c546494879e2"
GENERATED_TOKEN = "fresh-generated-epoch-token-0000000000000000000"
UNRELATED_TOKEN = "unrelated-legacy-epoch-token-000000000000000000"
TOKEN_FILE = "runtime-write-epoch-token"


def _active_epoch() -> ActiveRuntimeWriteEpoch:
    return ActiveRuntimeWriteEpoch(
        write_epoch_id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
        token_digest=ACTIVE_DIGEST,
        release_identity="release-a",
        release_generation=1,
    )


def _write_token(path: Path, value: str, mode: int = 0o600) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value, encoding="utf-8", newline="")
    path.chmod(mode)
    return path


def _legacy_root(tmp_path: Path, token: str | None, *, mode: int = 0o600) -> Path:
    root = tmp_path / "legacy" / "secrets"
    root.mkdir(parents=True)
    root.chmod(0o700)
    if token is not None:
        _write_token(root / TOKEN_FILE, token, mode)
    return root


def _runtime_file(tmp_path: Path, token: str = GENERATED_TOKEN) -> Path:
    return _write_token(tmp_path / "runtime" / TOKEN_FILE, token)


def test_fresh_database_leaves_runtime_token_untouched(tmp_path: Path) -> None:
    runtime = _runtime_file(tmp_path)

    result = recover_runtime_epoch_token(
        active_epoch=None, runtime_token_file=runtime, legacy_bundle_root=_legacy_root(tmp_path, ACTIVE_TOKEN)
    )

    assert result.outcome is RuntimeEpochRecoveryOutcome.NO_RETAINED_EPOCH
    assert runtime.read_text(encoding="utf-8") == GENERATED_TOKEN


def test_retained_database_with_matching_runtime_token_is_unchanged(tmp_path: Path) -> None:
    runtime = _runtime_file(tmp_path, ACTIVE_TOKEN)

    result = recover_runtime_epoch_token(
        active_epoch=_active_epoch(),
        runtime_token_file=runtime,
        legacy_bundle_root=_legacy_root(tmp_path, UNRELATED_TOKEN),
    )

    assert result.outcome is RuntimeEpochRecoveryOutcome.ALREADY_MATCHED
    assert runtime.read_text(encoding="utf-8") == ACTIVE_TOKEN


def test_matching_legacy_token_is_adopted_owner_only(tmp_path: Path) -> None:
    runtime = _runtime_file(tmp_path)
    legacy = _legacy_root(tmp_path, ACTIVE_TOKEN)

    result = recover_runtime_epoch_token(
        active_epoch=_active_epoch(), runtime_token_file=runtime, legacy_bundle_root=legacy
    )

    assert result.outcome is RuntimeEpochRecoveryOutcome.ADOPTED_LEGACY_TOKEN
    assert runtime.read_text(encoding="utf-8") == ACTIVE_TOKEN
    assert runtime.stat().st_mode & 0o777 == 0o600
    assert (legacy / TOKEN_FILE).read_text(encoding="utf-8") == ACTIVE_TOKEN
    assert sorted(path.name for path in runtime.parent.iterdir()) == [TOKEN_FILE]


@pytest.mark.parametrize("legacy_kind", ["unrelated", "missing-file", "missing-root", "no-root-argument"])
def test_unusable_legacy_state_fails_closed_without_changes(tmp_path: Path, legacy_kind: str) -> None:
    runtime = _runtime_file(tmp_path)
    legacy: Path | None
    if legacy_kind == "unrelated":
        legacy = _legacy_root(tmp_path, UNRELATED_TOKEN)
    elif legacy_kind == "missing-file":
        legacy = _legacy_root(tmp_path, None)
    elif legacy_kind == "missing-root":
        legacy = tmp_path / "absent"
    else:
        legacy = None

    with pytest.raises(AppException) as raised:
        recover_runtime_epoch_token(active_epoch=_active_epoch(), runtime_token_file=runtime, legacy_bundle_root=legacy)

    message = raised.value.message or ""
    assert runtime.read_text(encoding="utf-8") == GENERATED_TOKEN
    for secret in (ACTIVE_TOKEN, GENERATED_TOKEN, UNRELATED_TOKEN, ACTIVE_DIGEST):
        assert secret not in message
    assert "database was not changed" in message or "Neither the database" in message
    assert "recreate" not in message.lower()
    assert "db:cutover" in message


def test_legacy_token_file_with_group_readable_mode_is_rejected(tmp_path: Path) -> None:
    runtime = _runtime_file(tmp_path)
    legacy = _legacy_root(tmp_path, ACTIVE_TOKEN, mode=0o640)

    with pytest.raises(AppException) as raised:
        recover_runtime_epoch_token(active_epoch=_active_epoch(), runtime_token_file=runtime, legacy_bundle_root=legacy)

    assert runtime.read_text(encoding="utf-8") == GENERATED_TOKEN
    assert ACTIVE_TOKEN not in (raised.value.message or "")


def test_legacy_directory_with_open_permissions_is_rejected(tmp_path: Path) -> None:
    runtime = _runtime_file(tmp_path)
    legacy = _legacy_root(tmp_path, ACTIVE_TOKEN)
    legacy.chmod(0o755)

    with pytest.raises(AppException):
        recover_runtime_epoch_token(active_epoch=_active_epoch(), runtime_token_file=runtime, legacy_bundle_root=legacy)

    assert runtime.read_text(encoding="utf-8") == GENERATED_TOKEN


def test_symlinked_legacy_token_is_rejected(tmp_path: Path) -> None:
    runtime = _runtime_file(tmp_path)
    legacy = _legacy_root(tmp_path, None)
    target = _write_token(tmp_path / "elsewhere" / "token", ACTIVE_TOKEN)
    os.symlink(target, legacy / TOKEN_FILE)

    with pytest.raises(AppException):
        recover_runtime_epoch_token(active_epoch=_active_epoch(), runtime_token_file=runtime, legacy_bundle_root=legacy)

    assert runtime.read_text(encoding="utf-8") == GENERATED_TOKEN


def test_symlinked_legacy_root_is_not_used(tmp_path: Path) -> None:
    runtime = _runtime_file(tmp_path)
    real = _legacy_root(tmp_path, ACTIVE_TOKEN)
    link = tmp_path / "legacy-link"
    os.symlink(real, link)

    with pytest.raises(AppException):
        recover_runtime_epoch_token(active_epoch=_active_epoch(), runtime_token_file=runtime, legacy_bundle_root=link)

    assert runtime.read_text(encoding="utf-8") == GENERATED_TOKEN


def test_failed_atomic_replacement_removes_staging_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime = _runtime_file(tmp_path)
    legacy = _legacy_root(tmp_path, ACTIVE_TOKEN)

    def fail_replace(self: Path, target: Path) -> Path:
        raise OSError("replacement failed")

    monkeypatch.setattr(Path, "replace", fail_replace)

    with pytest.raises(OSError, match="replacement failed"):
        recover_runtime_epoch_token(active_epoch=_active_epoch(), runtime_token_file=runtime, legacy_bundle_root=legacy)

    assert runtime.read_text(encoding="utf-8") == GENERATED_TOKEN
    assert sorted(path.name for path in runtime.parent.iterdir()) == [TOKEN_FILE]


@pytest.mark.asyncio
@pytest.mark.parametrize("database_is_empty", [True, False])
async def test_read_retained_active_epoch_closes_manager_and_reads_only_nonempty_database(
    monkeypatch: pytest.MonkeyPatch,
    database_is_empty: bool,
) -> None:
    class Connection:
        async def __aenter__(self) -> Connection:
            return self

        async def __aexit__(self, *_: object) -> None:
            return None

        async def run_sync(self, callback: object) -> bool:
            assert callback is recovery_module.public_database_is_empty
            return database_is_empty

    manager = SimpleNamespace(
        engine=SimpleNamespace(connect=lambda: Connection()),
        close=AsyncMock(),
    )

    def make_database_manager(_url: str) -> SimpleNamespace:
        return manager

    expected_epoch = _active_epoch()
    read_epoch = AsyncMock(return_value=expected_epoch)
    monkeypatch.setattr(recovery_module, "DatabaseManager", make_database_manager)
    monkeypatch.setattr(recovery_module, "read_active_runtime_write_epoch_from_manager", read_epoch)

    result = await read_retained_active_epoch("postgresql://retained")

    assert result is (None if database_is_empty else expected_epoch)
    assert read_epoch.await_count == (0 if database_is_empty else 1)
    manager.close.assert_awaited_once()
