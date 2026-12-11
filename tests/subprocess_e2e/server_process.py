"""Real-subprocess launch/observe helper for `python -m filomesa server start`.

Owns exactly the mechanics real-subprocess-resource-exit needs to check the supervisor's closed process
result across a real process boundary:

- Provision a disposable Postgres database (mirrors tests/e2e/init_test_db.py).
- Launch the entrypoint as an actual `subprocess.Popen` child with a real env.
- Wait for the child's own liveness signal (`/health` for a successful boot, or process
  exit for an intentional startup failure) without assuming internal state.
- Observe resource-zero externally after the child exits: no live child process, and no
  file descriptors held open by (a since-reaped) pid.
- Send SIGTERM/SIGINT and wait for exit, for the clean-stop scenario.

This does not reimplement or duplicate the supervisor/consumer contracts themselves
(owned by public-start-stop-linearization/6b/6c) — it only observes their externally-visible effect.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import signal
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

import asyncpg
import httpx2
from pydantic import BaseModel, ConfigDict
from sqlalchemy.engine import make_url

from filomesa.infrastructure.database.capability_role_provisioning import (
    provision_capability_roles as _provision_capability_roles,
)
from tests.settings_factory import TEST_RUNTIME_WRITE_TOKEN

_HEALTH_POLL_INTERVAL_SECONDS = 0.2
_HEALTH_POLL_TIMEOUT_SECONDS = 30.0
_LOG_LINE_POLL_TIMEOUT_SECONDS = 10.0
_EXIT_POLL_INTERVAL_SECONDS = 0.05
_EXIT_POLL_TIMEOUT_SECONDS = 30.0
# Snapshot the process environment at import time (before any pytest fixture in
# tests/conftest.py's autouse `required_runtime_environment` calls monkeypatch.delenv/
# setenv on FILOMESA_STORAGE__* for unit-test isolation). The real subprocess launched
# here is a genuinely separate OS process — it must see the storage endpoint this
# sandbox's dev environment actually resolves to (`seaweedfs-s3` reachable via the
# hostname configured outside pytest), not whatever the current test's monkeypatch state
# happens to be.
_PRISTINE_ENVIRON = dict(os.environ)


def find_free_tcp_port() -> int:
    """Bind an ephemeral TCP port and release it for the child process to reuse."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _asyncpg_dsn(sqlalchemy_url: str) -> str:
    return make_url(sqlalchemy_url).set(drivername="postgresql").render_as_string(hide_password=False)


def _admin_dsn(sqlalchemy_url: str) -> str:
    return _asyncpg_dsn(make_url(sqlalchemy_url).set(database="postgres").render_as_string(hide_password=False))


async def create_disposable_database(base_url: str, database_name: str) -> None:
    """Create (dropping first if present) a disposable Postgres database."""
    conn = await asyncpg.connect(_admin_dsn(base_url))  # pyright: ignore[reportUnknownVariableType,reportUnknownMemberType]  # asyncpg lacks top-level stubs
    try:
        quoted = '"' + database_name.replace('"', '""') + '"'
        await conn.execute(f"DROP DATABASE IF EXISTS {quoted} WITH (FORCE)")  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
        await conn.execute(f"CREATE DATABASE {quoted}")  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
    finally:
        await conn.close()  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs


async def drop_disposable_database(base_url: str, database_name: str) -> None:
    """Drop a disposable Postgres database if it exists."""
    conn = await asyncpg.connect(_admin_dsn(base_url))  # pyright: ignore[reportUnknownVariableType,reportUnknownMemberType]  # asyncpg lacks top-level stubs
    try:
        quoted = '"' + database_name.replace('"', '""') + '"'
        await conn.execute(f"DROP DATABASE IF EXISTS {quoted} WITH (FORCE)")  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
    finally:
        await conn.close()  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs


async def provision_capability_roles(base_url: str) -> None:
    """Use the production role provisioner and its cluster-wide serialization lock."""
    await _provision_capability_roles(_admin_dsn(base_url))


async def create_runtime_login(base_url: str) -> tuple[str, str]:
    """Create a disposable login granted `filomesa_runtime` and return (login, password).

    Production application processes (including `server start`'s mandatory startup
    recovery sweep) only ever connect through the `filomesa_runtime` capability role,
    never through the database owner/admin login used for provisioning; a subprocess
    launch of the real entrypoint needs a URL that can actually pass that role-binding
    check (protected-db-epoch-runtime-write-ownership's "DB write epoch fence").
    """
    login = f"real_subprocess_resource_exit_runtime_{uuid.uuid4().hex[:12]}"
    password = f"runtime_{uuid.uuid4().hex}"
    conn = await asyncpg.connect(_admin_dsn(base_url))  # pyright: ignore[reportUnknownVariableType,reportUnknownMemberType]  # asyncpg lacks top-level stubs
    try:
        quoted_login = '"' + login.replace('"', '""') + '"'
        quoted_password = password.replace("'", "''")
        await conn.execute(  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
            f"CREATE ROLE {quoted_login} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
            f"INHERIT NOREPLICATION NOBYPASSRLS PASSWORD '{quoted_password}'"
        )
        await conn.execute(f"GRANT filomesa_runtime TO {quoted_login}")  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
    finally:
        await conn.close()  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
    return login, password


async def drop_database_login(base_url: str, login: str) -> None:
    conn = await asyncpg.connect(_admin_dsn(base_url))  # pyright: ignore[reportUnknownVariableType,reportUnknownMemberType]  # asyncpg lacks top-level stubs
    try:
        quoted_login = '"' + login.replace('"', '""') + '"'
        await conn.execute(f"DROP ROLE IF EXISTS {quoted_login}")  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
    finally:
        await conn.close()  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs


async def seed_runtime_epoch(database_url: str) -> None:
    """Activate `TEST_RUNTIME_WRITE_TOKEN` as the DB's active runtime write epoch.

    Matches tests/integration/conftest.py's `_seed_test_runtime_epoch`: without an active
    epoch row whose digest matches the token `base_subprocess_env` puts in the child's
    environment, every protected-table write (including the mandatory startup recovery
    sweep) fails the epoch fence regardless of role membership.
    """
    from sqlalchemy import text

    from filomesa.infrastructure.database.connection import DatabaseManager
    from filomesa.infrastructure.database.current_artifacts import (
        active_epoch_identity_function_sql,
    )

    db_manager = DatabaseManager(database_url)
    try:
        async with db_manager.engine.begin() as connection:
            await connection.execute(
                text(
                    """
                    INSERT INTO runtime_write_epochs (
                        id, token_digest, release_identity, release_generation, active, activated_at, created_at
                    )
                    VALUES (:id, :digest, 'real_subprocess_resource_exit-subprocess-test', 1, true, now(), now())
                    ON CONFLICT (token_digest) DO NOTHING
                    """
                ),
                {
                    "id": uuid.uuid4(),
                    "digest": hashlib.sha256(TEST_RUNTIME_WRITE_TOKEN.encode("utf-8")).hexdigest(),
                },
            )
            await connection.execute(text(active_epoch_identity_function_sql()))
    finally:
        await db_manager.close()


async def initialize_schema_and_runtime_login(admin_database_url: str, base_url: str) -> str:
    """Initialize schema/admin-user/epoch, then return a `filomesa_runtime`-bound URL.

    `database_provisioning_manager.check_database_health()` (the same startup gate `server start`
    runs) requires at least one active admin user to exist, so a real subprocess
    clean-stop/runtime-fatal scenario needs one even though these tests never
    authenticate. Kept independent of tests/e2e/fixtures.json.

    Schema creation, migrations, and the admin-user write run through the database
    owner login (`admin_database_url`); only the returned URL for actually launching
    `server start` is bound to the disposable `filomesa_runtime` login, matching how
    migrations vs. runtime traffic are provisioned in production.
    """
    from sqlalchemy.ext.asyncio import AsyncSession

    from filomesa.domain.services.password_service import PasswordDomainService
    from filomesa.infrastructure.database.connection import DatabaseManager
    from filomesa.infrastructure.database.models import UserRole
    from filomesa.infrastructure.database.provisioning import create_database_provisioning_manager
    from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
    from filomesa.infrastructure.security.password_hasher import BoundedPasswordHasher
    from filomesa.infrastructure.security.services import PasswordSecurityService
    from filomesa.usecase.user.create import CreateUserUseCase, CreateUserUseCaseRequest
    from tests.settings_factory import make_test_settings

    await provision_capability_roles(base_url)

    db_manager = DatabaseManager(admin_database_url)
    temp_settings = make_test_settings(admin_database_url)
    database_provisioning_manager = create_database_provisioning_manager(db_manager, temp_settings)

    initialized = await database_provisioning_manager.initialize_database()
    if not initialized:
        raise RuntimeError("Failed to initialize disposable test database schema")

    def session_factory() -> AsyncSession:
        return AsyncSession(db_manager.engine)

    uow = SqlAlchemyUnitOfWork(session_factory)
    password_service_impl = PasswordSecurityService()
    password_hasher = BoundedPasswordHasher(password_service_impl)
    try:
        password_service = PasswordDomainService(password_service_impl, password_hasher)
        create_user_usecase = CreateUserUseCase(uow, password_service)
        await create_user_usecase.execute(
            CreateUserUseCaseRequest(
                username="real_subprocess_resource_exit-admin",
                email=None,
                password="Z19g6d-admin-password-000!",
                role=UserRole.ADMIN,
            )
        )
    finally:
        password_hasher.close()

    await seed_runtime_epoch(admin_database_url)

    finalized = await database_provisioning_manager.finalize_database(initialized)
    if not finalized:
        raise RuntimeError("Failed to finalize disposable test database initialization")
    await db_manager.close()

    runtime_login, runtime_password = await create_runtime_login(base_url)
    return (
        make_url(admin_database_url)
        .set(username=runtime_login, password=runtime_password)
        .render_as_string(hide_password=False)
    )


def unique_test_database_name(prefix: str = "filomesa_real_subprocess_resource_exit") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def base_subprocess_env(*, database_url: str, port: int) -> dict[str, str]:
    """Build the child process environment for a real `server start` launch.

    Reuses the same runtime-write epoch token construction as
    tests/settings_factory.make_test_settings, and the same S3/storage endpoint
    conventions as taskfiles/Taskfile.test.yml's e2e:_core so both entrypoints agree on
    where the shared dev object storage lives.
    """
    env = dict(_PRISTINE_ENVIRON)
    env["FILOMESA_DATABASE_URL"] = database_url
    env["FILOMESA_API__HOST"] = "127.0.0.1"
    env["FILOMESA_API__PORT"] = str(port)
    # Unbuffered stdout: server.log is polled for sentinel lines (wait_for_log_line)
    # while the child is still running, which requires log output to reach the file
    # promptly rather than sitting in the child's block-buffered stdout pipe.
    env["PYTHONUNBUFFERED"] = "1"
    # The child's rich logging console snapshots color/terminal capability from this
    # inherited environment at import time, independent of stdout being a real file
    # (not a tty). An interactive parent shell's color-capable TERM/COLORTERM would
    # otherwise make the child emit ANSI codes into server.log, breaking this module's
    # and the tests' plain-substring sentinel checks (wait_for_log_line, "... not in
    # log" assertions) without any actual behavior difference to observe.
    env["NO_COLOR"] = "1"
    env["TERM"] = "dumb"
    env.pop("COLORTERM", None)
    env.pop("FORCE_COLOR", None)
    # This subprocess uses the explicit inline test token below. Remove a
    # development container's file-backed source so the settings model does
    # not receive both mutually-exclusive token sources. Keep this defensive
    # cleanup here as well as in the Taskfile so direct pytest runs behave the
    # same way as the public task entrypoint.
    env.pop("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN_FILE", None)
    env["FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN"] = TEST_RUNTIME_WRITE_TOKEN
    env.setdefault(
        "FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER", "real_subprocess_resource_exit-refresh-token-hash-pepper-0000"
    )
    env.setdefault(
        "FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER", "real_subprocess_resource_exit-auth-session-token-pepper-000"
    )
    for test_name, app_name in (
        ("FILOMESA_STORAGE_TEST_ACCESS_KEY_ID", "FILOMESA_STORAGE__ACCESS_KEY_ID"),
        ("FILOMESA_STORAGE_TEST_SECRET_ACCESS_KEY", "FILOMESA_STORAGE__SECRET_ACCESS_KEY"),
        ("FILOMESA_STORAGE_TEST_ENDPOINT_URL", "FILOMESA_STORAGE__ENDPOINT_URL"),
    ):
        value = env.pop(test_name, None)
        if value:
            env.setdefault(app_name, value)
    env.setdefault("FILOMESA_STORAGE__BUCKET", "filomesa-media")
    env.setdefault("FILOMESA_STORAGE__ACCESS_KEY_ID", "dev-only-seaweedfs-access-key")
    env.setdefault("FILOMESA_STORAGE__SECRET_ACCESS_KEY", "dev-only-seaweedfs-secret-key")
    env.setdefault("FILOMESA_STORAGE__REGION", "us-east-1")
    env.setdefault("FILOMESA_STORAGE__ENDPOINT_URL", "http://seaweedfs-s3:8333")
    env["FILOMESA_WORKFLOW_PRESETS_DIR"] = str(Path(__file__).resolve().parents[2] / "examples/workflow")
    return env


class ServerSubprocess(BaseModel):
    """A launched `python -m filomesa server start` child process under observation."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    process: subprocess.Popen[bytes]
    port: int
    log_path: Path

    @property
    def pid(self) -> int:
        return self.process.pid

    def is_alive(self) -> bool:
        return self.process.poll() is None

    def wait_for_health_ok(self, timeout: float = _HEALTH_POLL_TIMEOUT_SECONDS) -> None:
        """Poll `/health` until it responds 200, the process dies, or timeout elapses."""
        deadline = time.monotonic() + timeout
        last_error: Exception | None = None
        while time.monotonic() < deadline:
            if not self.is_alive():
                raise RuntimeError(
                    f"Server process exited (code={self.process.returncode}) before becoming healthy. "
                    f"Log:\n{self.read_log()}"
                )
            try:
                response = httpx2.get(f"http://127.0.0.1:{self.port}/health", timeout=2.0)
                if response.status_code == 200:
                    return
            except httpx2.HTTPError as error:
                last_error = error
            time.sleep(_HEALTH_POLL_INTERVAL_SECONDS)
        raise TimeoutError(f"Server never became healthy within {timeout}s (last_error={last_error})")

    def wait_for_log_line(self, sentinel: str, timeout: float = _LOG_LINE_POLL_TIMEOUT_SECONDS) -> None:
        """Poll the log file until it contains `sentinel`, the process dies, or timeout.

        Used to observe an externally-visible completion signal (e.g. fatal cleanup
        having reached a terminal state) rather than inferring it from timing.
        """
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if sentinel in self.read_log():
                return
            if not self.is_alive():
                raise RuntimeError(
                    f"Server process exited (code={self.process.returncode}) before logging "
                    f"{sentinel!r}. Log:\n{self.read_log()}"
                )
            time.sleep(_HEALTH_POLL_INTERVAL_SECONDS)
        raise TimeoutError(f"Server never logged {sentinel!r} within {timeout}s. Log:\n{self.read_log()}")

    def wait_for_exit(self, timeout: float = _EXIT_POLL_TIMEOUT_SECONDS) -> int:
        """Wait for the process to exit and return its exit code."""
        try:
            return self.process.wait(timeout=timeout)
        except subprocess.TimeoutExpired as error:
            raise TimeoutError(
                f"Server process (pid={self.pid}) did not exit within {timeout}s. Log:\n{self.read_log()}"
            ) from error

    def send_signal(self, sig: signal.Signals) -> None:
        if self.is_alive():
            self.process.send_signal(sig)

    def read_log(self) -> str:
        try:
            return self.log_path.read_text(errors="replace")
        except OSError:
            return "<no log available>"

    def kill_if_alive(self) -> None:
        if self.is_alive():
            self.process.kill()
            with contextlib.suppress(Exception):
                self.process.wait(timeout=5)


def launch_server_subprocess(
    *,
    database_url: str,
    port: int,
    log_path: Path,
    extra_env: dict[str, str] | None = None,
    reload: bool = False,
) -> ServerSubprocess:
    """Launch `python -m filomesa server start` as a real child process."""
    env = base_subprocess_env(database_url=database_url, port=port)
    if extra_env:
        env.update(extra_env)

    log_file = log_path.open("wb")
    try:
        command = [sys.executable, "-m", "filomesa", "server", "start"]
        if reload:
            command.append("--reload")
        command.append("--allow-insecure-cookies")
        process = subprocess.Popen(
            command,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            env=env,
            start_new_session=True,
        )
    finally:
        log_file.close()
    return ServerSubprocess(process=process, port=port, log_path=log_path)


def count_open_file_descriptors(pid: int) -> int:
    """Count entries under /proc/<pid>/fd (Linux-only; matches this project's CI host)."""
    fd_dir = Path(f"/proc/{pid}/fd")
    try:
        return len(list(fd_dir.iterdir()))
    except FileNotFoundError, PermissionError:
        return 0


def live_descendant_pids(session_pid: int) -> list[int]:
    """List pids under /proc still alive in the process session rooted at session_pid.

    `launch_server_subprocess` starts the child with `start_new_session=True`, so the
    server process is its own session leader (its pid equals its own session id, visible
    as the 6th whitespace-separated field after the `)` in `/proc/<pid>/stat`). Any
    process it spawns (directly or transitively) inherits that same session id and keeps
    it even if reparented to init after the session leader itself has already exited --
    unlike matching on PPid, which stops working the moment the parent is gone and would
    make this check pass vacuously for exactly the orphaned-descendant case it exists to
    catch.
    """
    descendants: list[int] = []
    proc_dir = Path("/proc")
    for entry in proc_dir.iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid == session_pid:
            continue
        try:
            stat_text = (entry / "stat").read_text()
        except FileNotFoundError, PermissionError, ProcessLookupError:
            continue
        # Format: "pid (comm) state ppid pgrp session ...". comm may itself contain
        # spaces/parens, so split on the last ")" before reading the numeric fields.
        after_comm = stat_text.rsplit(")", 1)[-1].split()
        session_id = int(after_comm[3])
        if session_id == session_pid:
            descendants.append(pid)
    return descendants


def pid_exists(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def run_setup_complete_subprocess(
    *,
    runtime_url: str,
    input_fd: int,
) -> subprocess.CompletedProcess[str]:
    """Run `filomesa setup complete` as a real OS process reading from `input_fd`.

    Used by the setup-complete no-leak coverage to prove the claim token and
    admin password passed on `input_fd` never appear in captured stdout/stderr
    or the process's own exception output. The parser's accepted arguments
    are tested separately without racing a short-lived process.
    """
    return subprocess.run(  # noqa: S603 - fixed argv, no shell, allowed subprocess helper module
        [sys.executable, "-m", "filomesa", "setup", "complete", runtime_url, "--input-fd", str(input_fd)],
        pass_fds=(input_fd,),
        capture_output=True,
        text=True,
        timeout=60,
    )


def run_cli_help_import_probe() -> subprocess.CompletedProcess[str]:
    """Run CLI help in a fresh process and report forbidden application imports."""
    script = (
        "import runpy,sys;sys.argv=['filomesa','--help'];"
        'exec(\'try:\\n runpy.run_module(\\"filomesa\\",run_name=\\"__main__\\")\\n'
        "except SystemExit as error:\\n assert error.code in (None,0)');"
        "assert all(name not in sys.modules for name in ("
        "'filomesa.presentation.app_factory','filomesa.presentation.router_registry',"
        "'filomesa.infrastructure.database.models'))"
    )
    return subprocess.run(  # noqa: S603 - fixed argv, no shell, CLI import probe helper
        [sys.executable, "-c", script], check=False, capture_output=True, text=True, timeout=30
    )
