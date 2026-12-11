"""Tests for forbidden module usage (abc, os.path, collections)."""

from pathlib import Path

from scripts.lint.py.architecture.check_forbidden_usage import check_file


class TestForbiddenAbcUsage:
    """Tests for forbidden abc module usage."""

    def test_abc_import(self, tmp_python_file: Path) -> None:
        """Test detection of abc.ABC import."""
        code = """
from abc import ABC

class MyInterface(ABC):
    pass
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 2
        messages = [v.message for v in violations]
        assert any("Importing abc.ABC is not allowed" in m for m in messages)
        assert any("typing.Protocol" in m for m in messages)

    def test_abc_module_import(self, tmp_python_file: Path) -> None:
        """Test detection of abc module import with attribute access."""
        code = """
import abc

class MyInterface(abc.ABC):
    pass
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "typing.Protocol" in violations[0].message


class TestForbiddenOsPathUsage:
    """Tests for forbidden os.path usage."""

    def test_os_path_import(self, tmp_python_file: Path) -> None:
        """Test detection of os.path import."""
        code = """
import os.path
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "os.path is forbidden" in violations[0].message
        assert "pathlib.Path" in violations[0].message

    def test_os_path_from_import(self, tmp_python_file: Path) -> None:
        """Test detection of from os import path."""
        code = """
from os import path
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "os.path is forbidden" in violations[0].message

    def test_os_path_from_os_path_import(self, tmp_python_file: Path) -> None:
        """Test detection of from os.path import."""
        code = """
from os.path import join
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "os.path is forbidden" in violations[0].message

    def test_os_path_attribute(self, tmp_python_file: Path) -> None:
        """Test detection of os.path attribute access."""
        code = """
import os
x = os.path.join("a", "b")
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "os.path is forbidden" in violations[0].message


class TestForbiddenCollectionsUsage:
    """Tests for forbidden collections module usage."""

    def test_collections_mapping(self, tmp_python_file: Path) -> None:
        """Test detection of collections.Mapping."""
        code = """
from collections import Mapping
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "collections.Mapping is forbidden" in violations[0].message
        assert "collections.abc" in violations[0].message

    def test_collections_sequence(self, tmp_python_file: Path) -> None:
        """Test detection of collections.Sequence."""
        code = """
from collections import Sequence
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "collections.Sequence is forbidden" in violations[0].message

    def test_collections_iterable(self, tmp_python_file: Path) -> None:
        """Test detection of collections.Iterable."""
        code = """
from collections import Iterable
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "collections.Iterable is forbidden" in violations[0].message

    def test_collections_attribute_access(self, tmp_python_file: Path) -> None:
        """Test detection of collections attribute access."""
        code = """
import collections
x: collections.Mapping
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "collections.Mapping is forbidden" in violations[0].message


class TestForbiddenAsyncioCreateTaskUsage:
    """Tests for restricted asyncio.create_task usage."""

    def test_asyncio_create_task_forbidden_outside_maintenance(self, tmp_python_file: Path) -> None:
        """Direct asyncio.create_task calls should be rejected in production code."""
        code = """
import asyncio

async def run(coro):
    return asyncio.create_task(coro)
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "asyncio.create_task() is forbidden" in violations[0].message
        assert "BackgroundTaskSupervisor.submit()" in violations[0].message

    def test_asyncio_create_task_module_alias_forbidden(self, tmp_python_file: Path) -> None:
        """Module aliases should not bypass the restriction."""
        code = """
import asyncio as aio

async def run(coro):
    return aio.create_task(coro)
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "asyncio.create_task() is forbidden" in violations[0].message

    def test_asyncio_create_task_direct_import_alias_forbidden(self, tmp_python_file: Path) -> None:
        """Direct import aliases should not bypass the restriction."""
        code = """
from asyncio import create_task as spawn

async def run(coro):
    return spawn(coro)
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "asyncio.create_task() is forbidden" in violations[0].message

    def test_asyncio_create_task_allowed_in_scheduler(self, tmp_path: Path) -> None:
        """The maintenance scheduler is an allowed task owner."""
        scheduler = tmp_path / "filomesa" / "infrastructure" / "maintenance" / "scheduler.py"
        scheduler.parent.mkdir(parents=True)
        scheduler.write_text(
            """
import asyncio

async def run(coro):
    return asyncio.create_task(coro)
"""
        )
        assert check_file(scheduler) == []

    def test_asyncio_create_task_allowed_in_supervisor(self, tmp_path: Path) -> None:
        """The background task supervisor is an allowed task owner."""
        supervisor = tmp_path / "filomesa" / "infrastructure" / "maintenance" / "supervisor.py"
        supervisor.parent.mkdir(parents=True)
        supervisor.write_text(
            """
import asyncio

async def run(coro):
    return asyncio.create_task(coro)
"""
        )
        assert check_file(supervisor) == []

    def test_asyncio_create_task_allowed_in_tests(self, tmp_path: Path) -> None:
        """Tests may create tasks to drive cancellation and async iterator scenarios."""
        test_file = tmp_path / "tests" / "unit" / "test_async_behavior.py"
        test_file.parent.mkdir(parents=True)
        test_file.write_text(
            """
import asyncio

async def test_run(coro):
    task = asyncio.create_task(coro)
    await task
"""
        )
        assert check_file(test_file) == []
