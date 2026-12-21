"""Launch an isolated, deterministic local application check."""

from __future__ import annotations

import argparse
import asyncio
import errno
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Coroutine
from pathlib import Path
from typing import Any

from contract import (
    CleanupStatus,
    DatabaseCleanupStatus,
    FakeScenario,
    RunUserRole,
    StorageCleanupStatus,
    UpstreamMode,
    load_jsonl_script,
)
from pydantic import BaseModel, ConfigDict, StrictInt, StrictStr

from filomesa.domain.value_objects.user_role import UserRole

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATABASE_ENV = "FILOMESA_DATABASE_URL"
ALLOW_ENV = "FILOMESA_BROWSER_CHECK_ALLOW"
DEFAULT_PORT_RETRIES = 3
MAX_PORT_RETRIES = 10


class RunArtifact(BaseModel):
    """Non-secret receipt for one launcher run."""

    model_config = ConfigDict(extra="forbid")

    run_id: StrictStr
    mode: UpstreamMode
    scenario: FakeScenario
    run_user_role: RunUserRole
    run_directory: Path
    backend_port: StrictInt
    frontend_port: StrictInt
    fake_port: StrictInt | None = None
    user_id: StrictStr | None = None
    database_cleanup_status: DatabaseCleanupStatus = DatabaseCleanupStatus.PENDING
    storage_cleanup_status: StorageCleanupStatus = StorageCleanupStatus.PENDING
    cleanup_status: CleanupStatus = CleanupStatus.PENDING
    exit_code: StrictInt | None = None


class OwnedProcess:
    """A process and process group owned by this launcher."""

    def __init__(self, label: str, process: subprocess.Popen[bytes], log_path: Path) -> None:
        self.label = label
        self.process = process
        self.log_path = log_path

    def stop(self) -> None:
        if self.process.poll() is not None:
            return
        try:
            os.killpg(self.process.pid, signal.SIGTERM)
            self.process.wait(timeout=8)
        except ProcessLookupError, subprocess.TimeoutExpired:
            try:
                os.killpg(self.process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            self.process.wait(timeout=8)


class PortConflictError(RuntimeError):
    """A launcher-owned service could not bind its selected port."""


def _child_preexec(parent_pid: int) -> None:
    """Arm a parent-death signal for each process owned by this launcher."""
    if sys.platform == "linux":
        import ctypes

        libc = ctypes.CDLL("libc.so.6")
        if libc.prctl(1, signal.SIGTERM, 0, 0, 0) != 0:
            os._exit(127)
    if os.getppid() != parent_pid:
        os._exit(127)


def allocate_private_ports() -> tuple[int, int, int]:
    """Reserve candidate ports without probing shared development ports."""
    sockets: list[socket.socket] = []
    try:
        for _ in range(3):
            candidate = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            candidate.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            candidate.bind(("127.0.0.1", 0))
            sockets.append(candidate)
        ports = tuple(candidate.getsockname()[1] for candidate in sockets)
        if len(set(ports)) != 3 or 25070 in ports or 25071 in ports:
            raise RuntimeError("private port allocator returned an invalid port pair")
        return ports  # type: ignore[return-value]  # tuple length is fixed above
    except OSError as error:
        if error.errno == errno.EADDRINUSE:
            raise PortConflictError("a private port became unavailable during allocation") from error
        raise
    finally:
        for candidate in sockets:
            candidate.close()


def _log_reports_port_conflict(log_path: Path) -> bool:
    try:
        log = log_path.read_text(encoding="utf-8", errors="replace").lower()
    except OSError:
        return False
    return "address already in use" in log or "eaddrinuse" in log or ("port" in log and "already in use" in log)


def _wait_for_url(url: str, *, process: OwnedProcess, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    last_error = "not ready"
    while time.monotonic() < deadline:
        if process.process.poll() is not None:
            message = f"{process.label} exited with {process.process.returncode}; see {process.log_path}"
            if _log_reports_port_conflict(process.log_path):
                raise PortConflictError(message)
            raise RuntimeError(message)
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if 200 <= response.status < 500:
                    return
        except (OSError, urllib.error.URLError) as error:
            last_error = str(error)
        time.sleep(0.2)
    raise RuntimeError(f"timed out waiting for {process.label} at {url}: {last_error}")


def _write_secret(path: Path, username: str, password: str) -> None:
    path.write_text(json.dumps({"username": username, "password": password}), encoding="utf-8")
    path.chmod(0o600)


async def _create_run_user(database_url: str, username: str, password: str, role: RunUserRole) -> tuple[str, str]:
    from sqlalchemy.ext.asyncio import AsyncSession

    from filomesa.domain.errors.codes import AuthErrorCode
    from filomesa.domain.errors.exceptions import AppException
    from filomesa.domain.services.password_service import PasswordDomainService
    from filomesa.infrastructure.database.connection import DatabaseManager
    from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
    from filomesa.infrastructure.security.password_hasher import BoundedPasswordHasher
    from filomesa.infrastructure.security.services import PasswordSecurityService
    from filomesa.usecase.user.create_browser_check import (
        CreateBrowserCheckUserUseCase,
        CreateBrowserCheckUserUseCaseRequest,
    )

    db_manager = DatabaseManager(database_url)
    password_hasher = BoundedPasswordHasher(PasswordSecurityService())
    try:

        def uow_factory() -> SqlAlchemyUnitOfWork:
            return SqlAlchemyUnitOfWork(lambda: AsyncSession(db_manager.engine))

        probe = uow_factory()
        async with probe:
            admins = await probe.user.get_active_admins_for_update()
            await probe.commit()
        if not admins:
            raise AppException(AuthErrorCode.USER_NOT_FOUND, "an active admin is required for cleanup")
        result = await CreateBrowserCheckUserUseCase(
            uow=uow_factory(), password_service=PasswordDomainService(PasswordSecurityService(), password_hasher)
        ).execute(CreateBrowserCheckUserUseCaseRequest(username=username, password=password, role=UserRole(role.value)))
        return str(result.user.id), str(admins[0].id)
    finally:
        password_hasher.close()
        await db_manager.close()


async def _delete_run_user(
    database_url: str,
    user_id: str,
    actor_user_id: str,
) -> DatabaseCleanupStatus:
    from sqlalchemy.ext.asyncio import AsyncSession

    from filomesa.domain.errors.codes import ServerErrorCode
    from filomesa.domain.errors.exceptions import AppException
    from filomesa.domain.services.password_service import PasswordDomainService
    from filomesa.infrastructure.config.environment_settings import EnvironmentSettings
    from filomesa.infrastructure.database.connection import DatabaseManager
    from filomesa.infrastructure.database.runtime_write_contract import (
        RuntimeWriteIssuerId,
        RuntimeWriteOwnerProof,
    )
    from filomesa.infrastructure.database.unit_of_work import RuntimeWriteUnitOfWorkIssuer
    from filomesa.infrastructure.security.password_hasher import BoundedPasswordHasher
    from filomesa.infrastructure.security.services import PasswordSecurityService
    from filomesa.usecase.user.delete import DeleteUserUseCase, DeleteUserUseCaseRequest

    db_manager = DatabaseManager(database_url)
    hasher = BoundedPasswordHasher(PasswordSecurityService())
    try:
        # Deleting a user is a protected runtime write: it needs the current epoch token and a registered owner.
        epoch_token = EnvironmentSettings().runtime_write.epoch_token  # pyright: ignore[reportCallIssue]  # Values come from environment.
        uow = RuntimeWriteUnitOfWorkIssuer(
            lambda: AsyncSession(db_manager.engine),
            epoch_token,
            RuntimeWriteOwnerProof(
                issuer_id=RuntimeWriteIssuerId.BROWSER_CHECK_CLEANUP,
                identity="browser-check-user-cleanup",
            ),
        ).issue()
        try:
            await DeleteUserUseCase(
                uow,
                PasswordDomainService(PasswordSecurityService(), hasher),
                None,
            ).execute(
                DeleteUserUseCaseRequest(
                    user_id=uuid.UUID(user_id),
                    actor_user_id=uuid.UUID(actor_user_id),
                    require_active_admin=True,
                    cleanup_storage=False,
                )
            )
        except AppException as error:
            if error.error_code is ServerErrorCode.NOT_FOUND:
                return DatabaseCleanupStatus.ALREADY_DELETED
            raise
        return DatabaseCleanupStatus.DELETED
    finally:
        hasher.close()
        await db_manager.close()


def _write_receipt(artifact: RunArtifact) -> None:
    """Persist the non-secret run receipt."""
    receipt_path = artifact.run_directory / "run.json"
    receipt_path.write_text(artifact.model_dump_json(indent=2), encoding="utf-8")


def _delete_run_user_storage(database_url: str, user_id: str) -> None:
    """Delete a run user's object prefix after its database row is committed."""
    from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder
    from filomesa.infrastructure.storage.s3 import S3StorageService
    from filomesa.presentation.app_factory import load_runtime_settings

    settings = _run_async(load_runtime_settings(database_url))
    storage = S3StorageService(settings.storage)  # type: ignore[union-attr]
    _run_async(storage.delete_prefix(MediaKeyBuilder.user_prefix(user_id=uuid.UUID(user_id))))


def _cleanup_run_user(artifact: RunArtifact, database_url: str, actor_id: str) -> RunArtifact:
    """Run database cleanup, then storage cleanup, recording each outcome independently."""
    try:
        database_status = _run_async(_delete_run_user(database_url, artifact.user_id or "", actor_id))
    except Exception:
        return artifact.model_copy(
            update={
                "database_cleanup_status": DatabaseCleanupStatus.FAILED,
                "storage_cleanup_status": StorageCleanupStatus.NOT_ATTEMPTED,
                "cleanup_status": CleanupStatus.DB_FAILED,
            }
        )

    try:
        _delete_run_user_storage(database_url, artifact.user_id or "")
    except Exception:
        return artifact.model_copy(
            update={
                "database_cleanup_status": database_status,
                "storage_cleanup_status": StorageCleanupStatus.FAILED,
                "cleanup_status": CleanupStatus.STORAGE_PENDING,
            }
        )
    return artifact.model_copy(
        update={
            "database_cleanup_status": database_status,
            "storage_cleanup_status": StorageCleanupStatus.DELETED,
            "cleanup_status": CleanupStatus.DELETED,
        }
    )


def retry_storage_cleanup(receipt_path: Path, *, database_url: str | None = None) -> int:
    """Retry only object cleanup for a receipt whose database cleanup already completed."""
    artifact = RunArtifact.model_validate_json(receipt_path.read_text(encoding="utf-8"))
    if receipt_path.name != "run.json" or receipt_path.resolve().parent != artifact.run_directory.resolve():
        raise ValueError("receipt path does not match its recorded run directory")
    if artifact.cleanup_status is not CleanupStatus.STORAGE_PENDING:
        raise ValueError("receipt is not waiting for storage cleanup")
    if artifact.user_id is None:
        raise ValueError("receipt has no user ID")
    db_url = database_url or os.environ.get(DEFAULT_DATABASE_ENV)
    if not db_url:
        raise RuntimeError(f"{DEFAULT_DATABASE_ENV} is required")
    try:
        _delete_run_user_storage(db_url, artifact.user_id)
    except Exception:
        return 1
    _write_receipt(
        artifact.model_copy(
            update={
                "storage_cleanup_status": StorageCleanupStatus.DELETED,
                "cleanup_status": CleanupStatus.DELETED,
            }
        )
    )
    return 0


def _final_exit_code(artifact: RunArtifact) -> int:
    """Preserve a successful zero exit code while defaulting missing results to failure."""
    return artifact.exit_code if artifact.exit_code is not None else 1


def _run_async[T](coro: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(coro)


def _start_process(label: str, command: list[str], env: dict[str, str], log_path: Path) -> OwnedProcess:
    stream = log_path.open("wb")
    parent_pid = os.getpid()
    try:
        process = subprocess.Popen(
            command,
            cwd=REPO_ROOT,
            env=env,
            stdout=stream,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            preexec_fn=lambda: _child_preexec(parent_pid),
        )
    finally:
        stream.close()
    return OwnedProcess(label, process, log_path)


def _stop_processes(processes: list[OwnedProcess]) -> None:
    for process in reversed(processes):
        process.stop()


def _start_fake_services(
    run_directory: Path,
    base_env: dict[str, str],
    scenario: FakeScenario,
    run_id: str,
) -> tuple[list[OwnedProcess], tuple[int, int, int]]:
    fake_port, backend_port, frontend_port = allocate_private_ports()
    processes: list[OwnedProcess] = []
    fake_url = f"http://127.0.0.1:{fake_port}/v1"
    try:
        processes.append(
            _start_process(
                "fake upstream",
                [
                    sys.executable,
                    str(Path(__file__).with_name("fake_upstream.py")),
                    "--port",
                    str(fake_port),
                    "--scenario",
                    scenario.value,
                ],
                base_env,
                run_directory / "fake.log",
            )
        )
        _wait_for_url(f"http://127.0.0.1:{fake_port}/health", process=processes[-1])

        backend_env = dict(base_env)
        backend_env["FILOMESA_API__PORT"] = str(backend_port)
        processes.append(
            _start_process(
                "backend",
                [
                    sys.executable,
                    "-m",
                    "filomesa",
                    "server",
                    "start",
                    "--dev-frontend-ports",
                    str(frontend_port),
                    "--dev-hosts",
                    "localhost,127.0.0.1",
                    "--allow-insecure-cookies",
                    "--browser-check-fake-upstream-url",
                    fake_url,
                    "--browser-check-provider-id",
                    f"browser-check-{run_id}",
                ],
                backend_env,
                run_directory / "backend.log",
            )
        )
        _wait_for_url(f"http://127.0.0.1:{backend_port}/health", process=processes[-1])

        frontend_env = dict(base_env)
        frontend_env["VITE_FILOMESA_API_URL"] = f"http://127.0.0.1:{backend_port}"
        frontend_env["CHOKIDAR_USEPOLLING"] = "true"
        processes.append(
            _start_process(
                "frontend",
                [
                    "uv",
                    "run",
                    "pnpm",
                    "exec",
                    "vite",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(frontend_port),
                    "--strictPort",
                    "--bypass-lock",
                ],
                frontend_env,
                run_directory / "frontend.log",
            )
        )
        _wait_for_url(f"http://127.0.0.1:{frontend_port}/", process=processes[-1])
    except Exception:
        _stop_processes(processes)
        raise
    return processes, (fake_port, backend_port, frontend_port)


def _start_fake_services_with_retries(
    run_directory: Path,
    base_env: dict[str, str],
    scenario: FakeScenario,
    run_id: str,
    port_retries: int,
) -> tuple[list[OwnedProcess], tuple[int, int, int]]:
    for attempt in range(port_retries + 1):
        try:
            return _start_fake_services(run_directory, base_env, scenario, run_id)
        except PortConflictError:
            if attempt >= port_retries:
                raise
    raise AssertionError("port startup retry loop did not return or raise")


def _parse_port_retries(value: str) -> int:
    try:
        retries = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("port retries must be an integer") from error
    if not 0 <= retries <= MAX_PORT_RETRIES:
        raise argparse.ArgumentTypeError(f"port retries must be between 0 and {MAX_PORT_RETRIES}")
    return retries


def run(
    script_path: Path,
    *,
    mode: UpstreamMode = UpstreamMode.FAKE,
    scenario: FakeScenario = FakeScenario.NORMAL,
    run_user_role: RunUserRole = RunUserRole.USER,
    database_url: str | None = None,
    credentials_path: Path | None = None,
    port_retries: int = DEFAULT_PORT_RETRIES,
) -> int:
    """Run one isolated check and retain its artifacts for inspection."""
    if not 0 <= port_retries <= MAX_PORT_RETRIES:
        raise ValueError(f"port_retries must be between 0 and {MAX_PORT_RETRIES}")
    run_id = uuid.uuid4().hex
    run_directory = Path(tempfile.mkdtemp(prefix=f"browser-check-{run_id}-"))
    artifact = RunArtifact(
        run_id=run_id,
        mode=mode,
        scenario=scenario,
        run_user_role=run_user_role,
        run_directory=run_directory,
        backend_port=0,
        frontend_port=0,
    )
    (run_directory / "screenshots").mkdir()
    script_copy = run_directory / "script.jsonl"
    script_copy.write_bytes(script_path.read_bytes())
    load_jsonl_script(script_copy)
    (run_directory / "run.json").write_text(artifact.model_dump_json(indent=2), encoding="utf-8")

    secret_dir = Path(tempfile.mkdtemp(prefix="browser-check-secret-"))
    secret_path = secret_dir / "credentials.json"
    processes: list[OwnedProcess] = []
    actor_id: str | None = None
    db_url = database_url or os.environ.get(DEFAULT_DATABASE_ENV)
    if mode is UpstreamMode.FAKE and not db_url:
        raise RuntimeError(f"{DEFAULT_DATABASE_ENV} is required")
    try:
        if mode is UpstreamMode.FAKE:
            password = f"Aa1!{secrets.token_urlsafe(24)}"
            username = f"browser-check-{run_id}"
            user_id, actor_id = _run_async(_create_run_user(db_url, username, password, run_user_role))  # type: ignore[assignment]
            _write_secret(secret_path, username, password)
            base_env = dict(os.environ)
            base_env["NODE_ENV"] = "development"
            base_env[ALLOW_ENV] = "1"
            processes, (fake_port, backend_port, frontend_port) = _start_fake_services_with_retries(
                run_directory,
                base_env,
                scenario,
                run_id,
                port_retries,
            )
            artifact = artifact.model_copy(
                update={
                    "user_id": user_id,
                    "fake_port": fake_port,
                    "backend_port": backend_port,
                    "frontend_port": frontend_port,
                }
            )
            driver = _start_process(
                "driver",
                [
                    sys.executable,
                    str(Path(__file__).with_name("driver.py")),
                    str(script_copy),
                    f"http://127.0.0.1:{frontend_port}",
                    str(secret_path),
                ],
                base_env,
                run_directory / "driver.log",
            )
            processes.append(driver)
            exit_code = driver.process.wait()
        else:
            if scenario is not FakeScenario.NORMAL:
                raise ValueError("real mode only supports the normal scenario")
            if credentials_path is None:
                raise ValueError("real mode requires --credentials")
            exit_code = subprocess.run(
                [
                    sys.executable,
                    str(Path(__file__).with_name("driver.py")),
                    str(script_copy),
                    DEFAULT_FRONTEND_URL,
                    str(credentials_path),
                ],
                cwd=REPO_ROOT,
                check=False,
            ).returncode
        artifact = artifact.model_copy(update={"exit_code": exit_code})
    except Exception:
        artifact = artifact.model_copy(update={"exit_code": 1})
        raise
    finally:
        _stop_processes(processes)
        if mode is UpstreamMode.FAKE and actor_id and db_url and artifact.user_id:
            artifact = _cleanup_run_user(artifact, db_url, actor_id)
            if artifact.cleanup_status is not CleanupStatus.DELETED:
                artifact = artifact.model_copy(update={"exit_code": max(1, artifact.exit_code or 0)})
        secret_path.unlink(missing_ok=True)
        secret_dir.rmdir()
        _write_receipt(artifact)
    return _final_exit_code(artifact)


DEFAULT_FRONTEND_URL = "http://localhost:50000"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    script_group = parser.add_mutually_exclusive_group(required=True)
    script_group.add_argument("--script", type=Path)
    script_group.add_argument("--retry-receipt", type=Path)
    parser.add_argument("--upstream", choices=[mode.value for mode in UpstreamMode], default=UpstreamMode.FAKE)
    parser.add_argument("--scenario", choices=[item.value for item in FakeScenario], default=FakeScenario.NORMAL)
    parser.add_argument("--run-user-role", choices=[role.value for role in RunUserRole], default=RunUserRole.USER)
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--credentials", type=Path, default=None)
    parser.add_argument(
        "--port-retries",
        type=_parse_port_retries,
        default=DEFAULT_PORT_RETRIES,
        help=f"number of retries after a port conflict (0-{MAX_PORT_RETRIES}; default: {DEFAULT_PORT_RETRIES})",
    )
    args = parser.parse_args(argv)
    if args.retry_receipt is not None:
        return retry_storage_cleanup(args.retry_receipt, database_url=args.database_url)
    return run(
        args.script,
        mode=UpstreamMode(args.upstream),
        scenario=FakeScenario(args.scenario),
        run_user_role=RunUserRole(args.run_user_role),
        database_url=args.database_url,
        credentials_path=args.credentials,
        port_retries=args.port_retries,
    )


if __name__ == "__main__":
    raise SystemExit(main())
