"""Tests for scripts.check_async_shield_timeout."""

from __future__ import annotations

import ast
from pathlib import Path

from scripts.lint.py.architecture.check_async_shield_timeout import (
    _collect_import_names,
    _has_exemption,
    _is_wait_for_call,
    _wait_for_has_timeout,
    check_file,
    run_check,
)


def _write_source(tmp_path: Path, source: str) -> Path:
    path = tmp_path / "sample.py"
    path.write_text(source, encoding="utf-8")
    return path


def test_allows_shield_wrapping_wait_for(tmp_path: Path) -> None:
    path = _write_source(
        tmp_path,
        """
import asyncio

async def f(coro):
    return await asyncio.shield(asyncio.wait_for(coro, timeout=1))
""",
    )

    assert check_file(path) == []


def test_allows_wait_for_wrapping_shield(tmp_path: Path) -> None:
    path = _write_source(
        tmp_path,
        """
import asyncio

async def f(future):
    return await asyncio.wait_for(asyncio.shield(future), timeout=1)
""",
    )

    assert check_file(path) == []


def test_flags_bare_shield(tmp_path: Path) -> None:
    path = _write_source(
        tmp_path,
        """
import asyncio

async def f(coro):
    return await asyncio.shield(coro)
""",
    )

    violations = check_file(path)

    assert len(violations) == 1
    assert "must be guarded" in violations[0].message


def test_flags_wait_for_wrapping_shield_without_timeout(tmp_path: Path) -> None:
    path = _write_source(
        tmp_path,
        """
import asyncio

async def f(future):
    return await asyncio.wait_for(asyncio.shield(future), timeout=None)
""",
    )

    assert len(check_file(path)) == 1


def test_flags_shield_wrapping_wait_for_without_timeout(tmp_path: Path) -> None:
    path = _write_source(
        tmp_path,
        """
import asyncio

async def f(coro):
    return await asyncio.shield(asyncio.wait_for(coro))
""",
    )

    assert len(check_file(path)) == 1


def test_flags_shield_wrapping_wait_for_with_none_timeout(tmp_path: Path) -> None:
    path = _write_source(
        tmp_path,
        """
import asyncio

async def f(coro):
    return await asyncio.shield(asyncio.wait_for(coro, timeout=None))
""",
    )

    assert len(check_file(path)) == 1


def test_allows_reasoned_exemption(tmp_path: Path) -> None:
    path = _write_source(
        tmp_path,
        """
import asyncio

async def f(coro):
    return await asyncio.shield(coro)  # lint: shield-timeout-exempt - already bounded by caller deadline
""",
    )

    assert check_file(path) == []


def test_exemption_requires_reason(tmp_path: Path) -> None:
    path = _write_source(
        tmp_path,
        """
import asyncio

async def f(coro):
    return await asyncio.shield(coro)  # lint: shield-timeout-exempt -
""",
    )

    assert len(check_file(path)) == 1


def test_supports_import_aliases(tmp_path: Path) -> None:
    path = _write_source(
        tmp_path,
        """
import asyncio as aio
from asyncio import shield as protect, wait_for as bound

async def f(coro, future):
    await aio.shield(aio.wait_for(coro, timeout=1))
    return await bound(protect(future), timeout=1)
""",
    )

    assert check_file(path) == []


def test_run_check_accepts_direct_file_targets(tmp_path: Path) -> None:
    path = _write_source(
        tmp_path,
        """
import asyncio

async def f(coro):
    return await asyncio.shield(coro)
""",
    )

    assert len(run_check((path,))) == 1


def test_wait_for_requires_non_none_timeout() -> None:
    tree = ast.parse("asyncio.wait_for(asyncio.shield(future), timeout=None)")
    call = next(node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute))

    assert _wait_for_has_timeout(call) is False


def test_collects_wait_for_alias() -> None:
    tree = ast.parse("from asyncio import wait_for as bound\nbound(coro, timeout=1)")
    names = _collect_import_names(tree)
    call = next(node for node in ast.walk(tree) if isinstance(node, ast.Call))

    assert _is_wait_for_call(call, names) is True


def test_has_exemption_requires_non_empty_reason() -> None:
    assert _has_exemption(["x  # lint: shield-timeout-exempt - reason"], 1) is True
    assert _has_exemption(["x  # lint: shield-timeout-exempt -"], 1) is False
