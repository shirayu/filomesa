"""Call-expression handling logic for forbidden usage detection."""

from __future__ import annotations

import ast
from pathlib import Path

from .models import Violation


class CallHandlerMixin(ast.NodeVisitor):
    """Mixin class providing call-expression handling methods."""

    path: Path
    violations: list[Violation]
    allow_print: bool
    is_test_file: bool
    is_e2e_test_file: bool
    asyncio_module_aliases: set[str]
    direct_asyncio_create_task_aliases: set[str]
    direct_process_execution_aliases: dict[str, str]
    subprocess_module_aliases: set[str]
    os_module_aliases: set[str]
    mock_aliases: set[str]
    asyncmock_aliases: set[str]
    magicmock_aliases: set[str]

    def _report(self, node: ast.AST, message: str) -> None:
        """Report a violation - must be implemented by subclass."""
        raise NotImplementedError("Subclass must implement _report")

    def _flatten_attribute(self, node: ast.Attribute) -> list[str]:
        """Flatten a dotted attribute chain - must be implemented by subclass."""
        raise NotImplementedError("Subclass must implement _flatten_attribute")

    def visit_Call(self, node: ast.Call) -> None:  # noqa: N802 - ast API naming
        self._check_print_call(node)
        self._check_process_execution_call(node)
        self._check_asyncio_create_task_call(node)
        if self.is_test_file:
            self._check_mock_call(node)
        if self.is_e2e_test_file:
            self._check_wait_for_timeout_call(node)
        self.generic_visit(node)

    def _check_wait_for_timeout_call(self, node: ast.Call) -> None:
        if isinstance(node.func, ast.Attribute) and node.func.attr == "wait_for_timeout":
            self._report(
                node,
                "page.wait_for_timeout() is forbidden in E2E tests; "
                "use dynamic waits such as expect(locator).to_be_visible() or page.wait_for_load_state().",
            )

    def _check_print_call(self, node: ast.Call) -> None:
        if self.allow_print:
            return
        if isinstance(node.func, ast.Name) and node.func.id == "print":
            self._report(
                node,
                "print() is forbidden; use rich_console.print() or rich_console.print_error() "
                "from filomesa.infrastructure.console instead.",
            )

    def _check_process_execution_call(self, node: ast.Call) -> None:
        if self._is_allowed_process_execution_file():
            return
        api_name = self._get_process_execution_api_name(node)
        if api_name:
            self._report(
                node,
                f"{api_name}() is forbidden; avoid ad hoc process execution. "
                "The only allowed direct usage is the Compose lifecycle shell-script test.",
            )

    def _check_asyncio_create_task_call(self, node: ast.Call) -> None:
        if self.is_test_file or self._is_allowed_asyncio_create_task_file():
            return
        if self._is_asyncio_create_task_call(node):
            self._report(
                node,
                "asyncio.create_task() is forbidden outside the maintenance scheduler/supervisor; "
                "use BackgroundTaskSupervisor.submit() or an explicit cleanup callback instead.",
            )

    def _is_asyncio_create_task_call(self, node: ast.Call) -> bool:
        if isinstance(node.func, ast.Attribute):
            parts = self._flatten_attribute(node.func)
            if len(parts) != 2:
                return False
            module_alias, attribute = parts
            return module_alias in self.asyncio_module_aliases and attribute == "create_task"
        if isinstance(node.func, ast.Name):
            return node.func.id in self.direct_asyncio_create_task_aliases
        return False

    def _is_allowed_asyncio_create_task_file(self) -> bool:
        path = self.path.as_posix()
        return path.endswith(
            (
                "filomesa/infrastructure/maintenance/scheduler.py",
                "filomesa/infrastructure/maintenance/supervisor.py",
            )
        )

    def _get_process_execution_api_name(self, node: ast.Call) -> str | None:
        if isinstance(node.func, ast.Attribute):
            parts = self._flatten_attribute(node.func)
            if len(parts) != 2:
                return None
            module_alias, attribute = parts
            if module_alias in self.subprocess_module_aliases and attribute in {
                "run",
                "Popen",
                "call",
                "check_call",
                "check_output",
            }:
                return f"subprocess.{attribute}"
            if module_alias in self.os_module_aliases and (
                attribute in {"system", "popen"} or attribute.startswith("spawn")
            ):
                return f"os.{attribute}"
            if module_alias in self.asyncio_module_aliases and attribute in {
                "create_subprocess_exec",
                "create_subprocess_shell",
            }:
                return f"asyncio.{attribute}"
            return None
        if isinstance(node.func, ast.Name):
            return self.direct_process_execution_aliases.get(node.func.id)
        return None

    def _is_allowed_process_execution_file(self) -> bool:
        return self.path.as_posix().endswith(
            (
                "tests/unit/containers/test_media_lifecycle_compose.py",
                # prod-container-engines/01-03: resolve the real external Compose CLI contract.
                "tests/unit/containers/test_production_compose_resolution.py",
                # https-access-simplification/01-03: follow Compose logs to observe the real HTTPS peer.
                "scripts/tools/https_proxy_peer.py",
                # quadlet-image-verification: host-side podman inspect of running dev containers.
                "scripts/tools/verify_dev_quadlet_images.py",
                # dev-host-container-deps: child interpreter with optional stdlib modules blocked.
                "tests/unit/containers/test_desktop_host_minimal_imports.py",
                # real-subprocess-resource-exit: real OS subprocess observing exit/resource behavior.
                "tests/subprocess_e2e/server_process.py",
                # e2e-watchdog-diagnostics / e2e-server-lifecycle: process-group + parent-death
                # supervision and real-process tests.
                "tests/e2e/watchdog.py",
                "tests/e2e/server_launcher.py",
                "tests/unit/e2e/test_server_launcher.py",
                "tests/unit/e2e/test_e2e_cleanup.py",
                "tests/unit/test_e2e_watchdog.py",
                # test-environment-isolation/01-01: real OS process boundary check that
                # tests.env_isolation_exec actually strips app config before exec.
                "tests/unit/test_env_isolation_exec_process_boundary.py",
            )
        )

    def _check_mock_call(self, node: ast.Call) -> None:
        if not isinstance(node.func, ast.Name):
            return
        mock_name = None
        if node.func.id in self.mock_aliases:
            mock_name = "Mock"
        elif node.func.id in self.asyncmock_aliases:
            mock_name = "AsyncMock"
        elif node.func.id in self.magicmock_aliases:
            mock_name = "MagicMock"

        if not mock_name:
            return

        has_spec = any(kw.arg == "spec" for kw in node.keywords)
        path_str = str(self.path)
        is_domain_or_usecase_test = "tests/unit/domain/" in path_str or "tests/unit/usecase/" in path_str

        if not has_spec and is_domain_or_usecase_test:
            self._report(
                node,
                f"{mock_name}() should have spec parameter for type safety; "
                f"use {mock_name}(spec=InterfaceClass) to catch invalid method calls.",
            )
