"""Tests for the infrastructure async task ownership check."""

from pathlib import Path

from scripts.lint.py.architecture.check_async_task_ownership import check_file


def test_flags_raw_asyncio_ensure_future(tmp_path: Path) -> None:
    path = tmp_path / "sample.py"
    path.write_text(
        """
import asyncio

async def run(coro):
    return asyncio.ensure_future(coro)
""",
        encoding="utf-8",
    )

    violations = check_file(path)

    assert len(violations) == 1
    assert "ensure_observed_future" in violations[0].message


def test_flags_direct_ensure_future_alias(tmp_path: Path) -> None:
    path = tmp_path / "sample.py"
    path.write_text(
        """
from asyncio import ensure_future as schedule

async def run(coro):
    return schedule(coro)
""",
        encoding="utf-8",
    )

    assert len(check_file(path)) == 1


def test_allows_the_observer_implementation() -> None:
    path = Path("filomesa/infrastructure/async_task_observer.py")

    assert check_file(path) == []
