"""Tests for forbidden statement usage (print, global)."""

from pathlib import Path

from scripts.lint.py.architecture.check_forbidden_usage import check_file


class TestForbiddenPrintUsage:
    """Tests for forbidden print() usage."""

    def test_print_in_source_file(self, tmp_python_file: Path) -> None:
        """Test detection of print() in source files."""
        code = """
print("Hello, World!")
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "print() is forbidden" in violations[0].message
        assert "rich_console" in violations[0].message

    def test_print_allowed_in_test_file(self, tmp_path: Path) -> None:
        """Test that print() is allowed in test files."""
        test_file = tmp_path / "test_example.py"
        code = """
print("Test output")
"""
        test_file.write_text(code)
        violations = check_file(test_file)
        assert len(violations) == 0

    def test_print_allowed_in_scripts_dir(self, tmp_path: Path) -> None:
        """Test that print() is allowed in scripts directory."""
        scripts_dir = tmp_path / "scripts"
        scripts_dir.mkdir()
        script_file = scripts_dir / "example.py"
        code = """
print("Script output")
"""
        script_file.write_text(code)
        violations = check_file(script_file)
        assert len(violations) == 0


class TestForbiddenWaitForTimeout:
    """Tests for forbidden page.wait_for_timeout() usage in E2E tests."""

    def test_wait_for_timeout_in_e2e_test(self, tmp_path: Path) -> None:
        e2e_file = tmp_path / "tests" / "e2e" / "test_example.py"
        e2e_file.parent.mkdir(parents=True)
        e2e_file.write_text("page.wait_for_timeout(1000)\n")
        violations = check_file(e2e_file)
        assert len(violations) == 1
        assert "wait_for_timeout() is forbidden" in violations[0].message

    def test_wait_for_timeout_allowed_outside_e2e(self, tmp_python_file: Path) -> None:
        tmp_python_file.write_text("page.wait_for_timeout(1000)\n")
        violations = check_file(tmp_python_file)
        assert len(violations) == 0

    def test_wait_for_timeout_multiple_calls_in_e2e(self, tmp_path: Path) -> None:
        e2e_file = tmp_path / "tests" / "e2e" / "test_example.py"
        e2e_file.parent.mkdir(parents=True)
        e2e_file.write_text("page.wait_for_timeout(1000)\npage.wait_for_timeout(500)\n")
        violations = check_file(e2e_file)
        assert len(violations) == 2


class TestForbiddenProcessExecution:
    """Tests for forbidden external process execution usage."""

    def test_subprocess_run_attribute_call(self, tmp_python_file: Path) -> None:
        code = """
import subprocess

subprocess.run(["echo", "hello"])
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "subprocess.run() is forbidden" in violations[0].message

    def test_subprocess_run_attribute_call_with_alias(self, tmp_python_file: Path) -> None:
        code = """
import subprocess as process

process.run(["echo", "hello"])
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "subprocess.run() is forbidden" in violations[0].message

    def test_subprocess_run_direct_import_call(self, tmp_python_file: Path) -> None:
        code = """
from subprocess import run

run(["echo", "hello"])
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "subprocess.run() is forbidden" in violations[0].message

    def test_subprocess_run_direct_import_call_with_alias(self, tmp_python_file: Path) -> None:
        code = """
from subprocess import run as execute

execute(["echo", "hello"])
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "subprocess.run() is forbidden" in violations[0].message

    def test_subprocess_popen_attribute_call(self, tmp_python_file: Path) -> None:
        code = """
import subprocess

subprocess.Popen(["echo", "hello"])
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "subprocess.Popen() is forbidden" in violations[0].message

    def test_subprocess_check_output_direct_import_call(self, tmp_python_file: Path) -> None:
        code = """
from subprocess import check_output

check_output(["echo", "hello"])
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "subprocess.check_output() is forbidden" in violations[0].message

    def test_os_system_attribute_call(self, tmp_python_file: Path) -> None:
        code = """
import os

os.system("echo hello")
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "os.system() is forbidden" in violations[0].message

    def test_os_spawn_direct_import_call_with_alias(self, tmp_python_file: Path) -> None:
        code = """
from os import spawnv as start_process

start_process(0, "/bin/echo", ["echo", "hello"])
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "os.spawnv() is forbidden" in violations[0].message

    def test_asyncio_create_subprocess_exec_attribute_call(self, tmp_python_file: Path) -> None:
        code = """
import asyncio

asyncio.create_subprocess_exec("echo", "hello")
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "asyncio.create_subprocess_exec() is forbidden" in violations[0].message

    def test_asyncio_create_subprocess_shell_direct_import_call(self, tmp_python_file: Path) -> None:
        code = """
from asyncio import create_subprocess_shell

create_subprocess_shell("echo hello")
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "asyncio.create_subprocess_shell() is forbidden" in violations[0].message

    def test_subprocess_run_allowed_for_compose_lifecycle_test(self, tmp_path: Path) -> None:
        test_file = tmp_path / "tests" / "unit" / "containers" / "test_media_lifecycle_compose.py"
        test_file.parent.mkdir(parents=True)
        test_file.write_text(
            """
import subprocess

subprocess.run(["echo", "hello"])
"""
        )
        assert check_file(test_file) == []

    def test_subprocess_run_allowed_for_https_peer_compose_log_command(self, tmp_path: Path) -> None:
        script_file = tmp_path / "scripts" / "tools" / "https_proxy_peer.py"
        script_file.parent.mkdir(parents=True)
        script_file.write_text(
            """
import subprocess

subprocess.run(["docker", "compose", "logs", "--follow"])
"""
        )
        assert check_file(script_file) == []

        unrelated_script = tmp_path / "scripts" / "tools" / "other.py"
        unrelated_script.write_text(
            """
import subprocess

subprocess.run(["docker", "compose", "logs", "--follow"])
"""
        )
        assert len(check_file(unrelated_script)) == 1

    def test_subprocess_popen_allowed_for_subprocess_e2e_server_process(self, tmp_path: Path) -> None:
        """tests/subprocess_e2e/server_process.py (real-subprocess-resource-exit) is the one place allowed to
        launch the entrypoint as a real OS subprocess to observe process exit/resource
        behavior from outside the process; every other file keeps the general ban."""
        test_file = tmp_path / "tests" / "subprocess_e2e" / "server_process.py"
        test_file.parent.mkdir(parents=True)
        test_file.write_text(
            """
import subprocess

subprocess.Popen(["python", "-m", "filomesa", "server", "start"])
"""
        )
        assert check_file(test_file) == []

    def test_subprocess_run_allowed_for_env_isolation_exec_process_boundary_test(self, tmp_path: Path) -> None:
        """tests/unit/test_env_isolation_exec_process_boundary.py (test-environment-isolation/01-01) is
        allowed to launch a real OS subprocess to prove the env isolation wrapper actually strips
        app config before exec, not just that its pure helper function returns the right list."""
        test_file = tmp_path / "tests" / "unit" / "test_env_isolation_exec_process_boundary.py"
        test_file.parent.mkdir(parents=True)
        test_file.write_text(
            """
import subprocess

subprocess.run(["python", "-c", "print('ok')"])
"""
        )
        assert check_file(test_file) == []


class TestForbiddenGlobalUsage:
    """Tests for forbidden global statement usage."""

    def test_global_statement(self, tmp_python_file: Path) -> None:
        """Test detection of global statements."""
        code = """
counter = 0

def increment():
    global counter
    counter += 1
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "global statements are forbidden" in violations[0].message
        assert "dependency injection" in violations[0].message

    def test_multiple_global_statements(self, tmp_python_file: Path) -> None:
        """Test detection of multiple global statements."""
        code = """
x = 0
y = 0

def modify():
    global x, y
    x += 1
    y += 1
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        # Each global variable creates a separate violation
        assert len(violations) == 2
        assert all("global statements are forbidden" in v.message for v in violations)
