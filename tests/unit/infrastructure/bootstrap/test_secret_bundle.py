"""Tests for the deployment secret bundle contract."""

from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.bootstrap import secret_bundle as secret_bundle_module
from filomesa.infrastructure.bootstrap.compose_secrets import materialize_compose_secrets
from filomesa.infrastructure.bootstrap.secret_bundle import (
    SECRET_BUNDLE_VERSION,
    SecretBundle,
    SecretBundleFile,
    SecretBundleScope,
    read_runtime_database_credential,
    read_secret_file,
)
from filomesa.infrastructure.bootstrap.secret_bundle import (
    ensure_secret_bundle as _ensure_secret_bundle,
)


def _generator() -> Callable[[], str]:
    values = iter(f"secret-{index}" for index in range(20))
    return lambda: next(values)


def ensure_secret_bundle(root: Path, *, generator: Callable[[], str]) -> SecretBundle:
    return _ensure_secret_bundle(root, SecretBundleScope.PROVISIONING, generator=generator)


def test_empty_scope_directories_are_filled_with_their_closed_owner_only_file_sets(tmp_path: Path) -> None:
    root = tmp_path / "secrets"

    bundle = ensure_secret_bundle(root, generator=_generator())
    runtime_root = tmp_path / "runtime-secrets"
    runtime_bundle = _ensure_secret_bundle(runtime_root, SecretBundleScope.RUNTIME, generator=_generator())

    assert bundle.version == SECRET_BUNDLE_VERSION
    assert tuple(sorted(path.name for path in root.iterdir())) == tuple(sorted(bundle.files))
    assert set(bundle.files) == {
        "bundle-version",
        "postgres-password",
        "runtime-database-login",
        "runtime-database-password",
    }
    assert set(runtime_bundle.files) == {
        "bundle-version",
        "auth-refresh-token-hash-pepper",
        "auth-session-token-hash-pepper",
        "runtime-write-epoch-token",
        "storage-access-key-id",
        "storage-secret-access-key",
    }
    assert (root / SecretBundleFile.VERSION).read_text(encoding="utf-8") == SECRET_BUNDLE_VERSION
    assert root.stat().st_mode & 0o777 == 0o700
    assert all(path.stat().st_mode & 0o777 == 0o600 for path in (*root.iterdir(), *runtime_root.iterdir()))


def test_complete_bundle_is_a_repeat_no_op(tmp_path: Path) -> None:
    root = tmp_path / "secrets"
    ensure_secret_bundle(root, generator=_generator())
    before = {path.name: path.read_bytes() for path in root.iterdir()}

    ensure_secret_bundle(root, generator=lambda: "replacement")

    assert {path.name: path.read_bytes() for path in root.iterdir()} == before


@pytest.mark.parametrize(
    "entries",
    [
        {SecretBundleFile.VERSION.value: SECRET_BUNDLE_VERSION},
        {SecretBundleFile.VERSION.value: SECRET_BUNDLE_VERSION, "unexpected": "value"},
    ],
)
def test_partial_or_unknown_bundle_is_rejected_without_repair(tmp_path: Path, entries: dict[str, str]) -> None:
    root = tmp_path / "secrets"
    root.mkdir(mode=0o700)
    for name, value in entries.items():
        (root / name).write_text(value, encoding="utf-8")
        (root / name).chmod(0o600)

    with pytest.raises(AppException) as error:
        ensure_secret_bundle(root, generator=_generator())

    assert error.value.error_code is ServerErrorCode.CONFIGURATION_ERROR
    assert {path.name for path in root.iterdir()} == set(entries)


def test_insecure_bundle_permissions_are_rejected(tmp_path: Path) -> None:
    root = tmp_path / "secrets"
    root.mkdir(mode=0o755)

    with pytest.raises(AppException, match="owner-only"):
        ensure_secret_bundle(root, generator=_generator())


@pytest.mark.parametrize("path_kind", ["file", "symlink"])
def test_non_directory_bundle_path_is_rejected(tmp_path: Path, path_kind: str) -> None:
    root = tmp_path / "secrets"
    if path_kind == "file":
        root.write_text("not-a-directory", encoding="utf-8")
    else:
        target = tmp_path / "target"
        target.mkdir()
        root.symlink_to(target, target_is_directory=True)

    with pytest.raises(AppException, match="not a directory"):
        ensure_secret_bundle(root, generator=_generator())


def test_empty_existing_directory_is_initialized(tmp_path: Path) -> None:
    root = tmp_path / "secrets"
    root.mkdir(mode=0o700)

    bundle = ensure_secret_bundle(root, generator=_generator())

    assert tuple(sorted(path.name for path in root.iterdir())) == tuple(sorted(bundle.files))


def test_initialization_rejects_bundle_changed_during_staging(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    root = tmp_path / "secrets"
    root.mkdir(mode=0o700)
    original_write_file = secret_bundle_module._write_file
    changed = False

    def create_competing_entry(path: Path, value: str) -> None:
        nonlocal changed
        if not changed:
            (root / "unexpected").write_text("changed", encoding="utf-8")
            (root / "unexpected").chmod(0o600)
            changed = True
        original_write_file(path, value)

    monkeypatch.setattr(secret_bundle_module, "_write_file", create_competing_entry)

    with pytest.raises(AppException, match="changed while it was being initialized"):
        ensure_secret_bundle(root, generator=_generator())

    assert (root / "unexpected").exists()
    assert not tuple(tmp_path.glob(".secrets.staging-*"))


def test_secret_bundle_rejects_insecure_entry_and_symlink(tmp_path: Path) -> None:
    root = tmp_path / "secrets"
    ensure_secret_bundle(root, generator=_generator())
    entry = root / SecretBundleFile.POSTGRES_PASSWORD
    entry.chmod(0o644)

    with pytest.raises(AppException, match="owner-only"):
        ensure_secret_bundle(root, generator=_generator())

    entry.chmod(0o600)
    replacement = tmp_path / "replacement"
    replacement.write_text("replacement", encoding="utf-8")
    replacement.chmod(0o600)
    entry.unlink()
    entry.symlink_to(replacement)

    with pytest.raises(AppException, match="regular file"):
        ensure_secret_bundle(root, generator=_generator())


def test_secret_bundle_rejects_invalid_version_and_entry_data(tmp_path: Path) -> None:
    root = tmp_path / "secrets"
    ensure_secret_bundle(root, generator=_generator())
    version = root / SecretBundleFile.VERSION
    version.write_text("unsupported", encoding="utf-8")
    version.chmod(0o600)

    with pytest.raises(AppException, match="version is not supported"):
        ensure_secret_bundle(root, generator=_generator())

    version.write_text(f"{SECRET_BUNDLE_VERSION}\n", encoding="utf-8")
    version.chmod(0o600)
    with pytest.raises(AppException, match="invalid trailing data"):
        ensure_secret_bundle(root, generator=_generator())


def test_legacy_flat_v1_bundle_is_rejected_without_migration(tmp_path: Path) -> None:
    root = tmp_path / "legacy-secrets"
    root.mkdir(mode=0o700)
    legacy_files = tuple(SecretBundleFile)
    for file in legacy_files:
        value = "filomesa-secret-bundle-v1" if file is SecretBundleFile.VERSION else "legacy-value"
        entry = root / file.value
        entry.write_text(value, encoding="utf-8")
        entry.chmod(0o600)
    before = {entry.name: entry.read_bytes() for entry in root.iterdir()}

    with pytest.raises(AppException, match="complete and contain only known files"):
        ensure_secret_bundle(root, generator=_generator())

    assert {entry.name: entry.read_bytes() for entry in root.iterdir()} == before


@pytest.mark.parametrize(
    "generator",
    [lambda: ""],
)
def test_secret_generation_rejects_invalid_or_duplicate_values(
    tmp_path: Path,
    generator: Callable[[], str],
) -> None:
    root = tmp_path / "secrets"

    with pytest.raises(AppException, match="generator returned"):
        ensure_secret_bundle(root, generator=generator)


def test_runtime_bundle_rejects_duplicate_authentication_peppers(tmp_path: Path) -> None:
    root = tmp_path / "runtime-secrets"
    values = iter(("same", "same", "epoch", "access", "secret"))

    with pytest.raises(AppException, match="duplicate authentication peppers"):
        _ensure_secret_bundle(root, SecretBundleScope.RUNTIME, generator=lambda: next(values))


def test_secret_bundle_cleans_staging_directory_when_write_fails(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    root = tmp_path / "secrets"
    original_write_file = secret_bundle_module._write_file
    writes = 0

    def fail_on_second_write(path: Path, value: str) -> None:
        nonlocal writes
        writes += 1
        if writes == 2:
            raise OSError("simulated secret write failure")
        original_write_file(path, value)

    monkeypatch.setattr(secret_bundle_module, "_write_file", fail_on_second_write)

    with pytest.raises(OSError, match="simulated secret write failure"):
        ensure_secret_bundle(root, generator=_generator())

    assert not root.exists()
    assert not tuple(tmp_path.glob(".secrets.staging-*"))


def test_secret_bundle_cleanup_tolerates_staging_path_already_moved(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    root = tmp_path / "secrets"
    original_replace = Path.replace

    def move_then_fail(path: Path, target: Path) -> Path:
        original_replace(path, target)
        raise OSError("simulated post-commit failure")

    monkeypatch.setattr(Path, "replace", move_then_fail)

    with pytest.raises(OSError, match="simulated post-commit failure"):
        ensure_secret_bundle(root, generator=_generator())

    assert root.is_dir()
    assert not tuple(tmp_path.glob(".secrets.staging-*"))


def test_read_secret_file_rejects_empty_and_trailing_data(tmp_path: Path) -> None:
    path = tmp_path / "secret"
    path.write_text("\n", encoding="utf-8")
    path.chmod(0o600)

    with pytest.raises(AppException, match="invalid trailing data"):
        read_secret_file(path)


def test_runtime_database_credential_reads_login_and_password_from_bundle(tmp_path: Path) -> None:
    root = tmp_path / "secrets"
    ensure_secret_bundle(root, generator=_generator())

    credential = read_runtime_database_credential(root)

    assert credential.login == "filomesa_runtime_app"
    assert credential.password.get_secret_value() == "secret-1"


def test_runtime_database_credential_rejects_changed_login(tmp_path: Path) -> None:
    root = tmp_path / "secrets"
    ensure_secret_bundle(root, generator=_generator())
    login_path = root / SecretBundleFile.RUNTIME_DATABASE_LOGIN
    login_path.write_text("unexpected-login", encoding="utf-8")
    login_path.chmod(0o600)

    with pytest.raises(AppException, match="runtime database login"):
        read_runtime_database_credential(root)


def test_materialize_compose_secrets_keeps_bundle_and_writes_separate_urls(tmp_path: Path) -> None:
    provisioning_root = tmp_path / "provisioning"
    runtime_root = tmp_path / "runtime"
    provisioning_bundle = provisioning_root / "secrets"
    runtime_bundle = runtime_root / "secrets"
    provisioning_database = provisioning_root / "database"
    runtime_database = runtime_root / "database"
    ensure_secret_bundle(provisioning_bundle, generator=_generator())
    _ensure_secret_bundle(runtime_bundle, SecretBundleScope.RUNTIME, generator=_generator())
    before = {path.name: path.read_bytes() for path in provisioning_bundle.iterdir()}

    materialize_compose_secrets(provisioning_bundle, runtime_bundle, provisioning_database, runtime_database)

    assert {path.name: path.read_bytes() for path in provisioning_bundle.iterdir()} == before
    assert (
        provisioning_database / "provisioning" / "database-url"
    ).read_text() == "postgresql+asyncpg://filomesa:secret-0@db:5432/filomesa"
    assert (
        runtime_database / "runtime" / "database-url"
    ).read_text() == "postgresql+asyncpg://filomesa_runtime_app:secret-1@db:5432/filomesa"
    operator_url = make_url((provisioning_database / "operator" / "database-url").read_text())
    assert operator_url.username == "filomesa_operator_app"
    assert operator_url.password
    assert all(
        path.stat().st_mode & 0o777 == 0o600
        for root in (provisioning_database, runtime_database)
        for path in root.glob("*/database-url")
    )


def test_materialize_compose_secrets_preserves_retained_operator_url(tmp_path: Path) -> None:
    provisioning_bundle = tmp_path / "provisioning-secrets"
    runtime_bundle = tmp_path / "runtime-secrets"
    provisioning_database = tmp_path / "provisioning-database"
    runtime_database = tmp_path / "runtime-database"
    ensure_secret_bundle(provisioning_bundle, generator=_generator())
    _ensure_secret_bundle(runtime_bundle, SecretBundleScope.RUNTIME, generator=_generator())

    materialize_compose_secrets(provisioning_bundle, runtime_bundle, provisioning_database, runtime_database)
    operator_path = provisioning_database / "operator" / "database-url"
    first_url = operator_path.read_text()

    materialize_compose_secrets(provisioning_bundle, runtime_bundle, provisioning_database, runtime_database)

    assert operator_path.read_text() == first_url


@pytest.mark.parametrize("kind", ["directory", "file"])
def test_materialize_compose_secrets_rejects_non_directory_output_path(tmp_path: Path, kind: str) -> None:
    provisioning_bundle = tmp_path / "provisioning-secrets"
    runtime_bundle = tmp_path / "runtime-secrets"
    provisioning_root = tmp_path / "provisioning-database"
    runtime_root = tmp_path / "runtime-database"
    ensure_secret_bundle(provisioning_bundle, generator=_generator())
    _ensure_secret_bundle(runtime_bundle, SecretBundleScope.RUNTIME, generator=_generator())
    provisioning_path = provisioning_root / "provisioning"
    provisioning_path.parent.mkdir()
    if kind == "directory":
        provisioning_path.symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    else:
        provisioning_path.write_text("not a directory")

    with pytest.raises(AppException, match="not a directory"):
        materialize_compose_secrets(provisioning_bundle, runtime_bundle, provisioning_root, runtime_root)


@pytest.mark.parametrize("kind", ["symlink", "directory"])
def test_materialize_compose_secrets_rejects_non_regular_output_file(tmp_path: Path, kind: str) -> None:
    provisioning_bundle = tmp_path / "provisioning-secrets"
    runtime_bundle = tmp_path / "runtime-secrets"
    provisioning_root = tmp_path / "provisioning-database"
    runtime_root = tmp_path / "runtime-database"
    ensure_secret_bundle(provisioning_bundle, generator=_generator())
    _ensure_secret_bundle(runtime_bundle, SecretBundleScope.RUNTIME, generator=_generator())
    materialize_compose_secrets(provisioning_bundle, runtime_bundle, provisioning_root, runtime_root)
    provisioning_path = provisioning_root / "provisioning" / "database-url"
    if kind == "symlink":
        provisioning_path.unlink()
        provisioning_path.symlink_to(tmp_path / "retained-url")
    else:
        provisioning_path.unlink()
        provisioning_path.mkdir()

    with pytest.raises(AppException, match="not a regular file"):
        materialize_compose_secrets(provisioning_bundle, runtime_bundle, provisioning_root, runtime_root)


@pytest.mark.parametrize(
    "operator_url",
    [
        "not a database URL",
        "postgresql+asyncpg://wrong_login:password@db:5432/filomesa",
        "postgresql+asyncpg://filomesa_operator_app@db:5432/filomesa",
    ],
)
def test_materialize_compose_secrets_rejects_invalid_retained_operator_url(tmp_path: Path, operator_url: str) -> None:
    provisioning_bundle = tmp_path / "provisioning-secrets"
    runtime_bundle = tmp_path / "runtime-secrets"
    provisioning_root = tmp_path / "provisioning-database"
    runtime_root = tmp_path / "runtime-database"
    ensure_secret_bundle(provisioning_bundle, generator=_generator())
    _ensure_secret_bundle(runtime_bundle, SecretBundleScope.RUNTIME, generator=_generator())
    materialize_compose_secrets(provisioning_bundle, runtime_bundle, provisioning_root, runtime_root)
    operator_path = provisioning_root / "operator" / "database-url"
    operator_path.write_text(operator_url, encoding="utf-8")
    operator_path.chmod(0o600)

    with pytest.raises(AppException, match="Operator database URL"):
        materialize_compose_secrets(provisioning_bundle, runtime_bundle, provisioning_root, runtime_root)
