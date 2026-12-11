"""Tests for scripts.check_raw_provider_async_for."""

from __future__ import annotations

import ast
from pathlib import Path
from unittest.mock import patch

from scripts.lint.py.providers.check_raw_provider_async_for import (
    _DirectAsyncForCollector,
    _get_inline_allowance,
    _has_timeout_guard,
    _iter_call_name,
    check_file,
    main,
)


class TestHasTimeoutGuard:
    def test_returns_true_for_asyncio_timeout(self) -> None:
        src = """
async def f():
    async with asyncio.timeout(5):
        pass
"""
        tree = ast.parse(src)
        func = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef))
        assert _has_timeout_guard(func) is True

    def test_returns_true_for_asyncio_wait_for(self) -> None:
        src = """
async def f():
    await asyncio.wait_for(coro(), timeout=10)
"""
        tree = ast.parse(src)
        func = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef))
        assert _has_timeout_guard(func) is True

    def test_returns_true_for_bare_timeout_name(self) -> None:
        src = """
async def f():
    async with timeout(5):
        pass
"""
        tree = ast.parse(src)
        func = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef))
        assert _has_timeout_guard(func) is True

    def test_returns_false_when_no_timeout(self) -> None:
        src = """
async def f():
    async for item in upstream():
        yield item
"""
        tree = ast.parse(src)
        func = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef))
        assert _has_timeout_guard(func) is False


class TestIterCallName:
    def test_returns_name_for_simple_call(self) -> None:
        src = "async for x in foo(): pass"
        tree = ast.parse(src)
        async_for = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFor))
        assert _iter_call_name(async_for.iter) == "foo"

    def test_returns_attr_for_method_call(self) -> None:
        src = "async for x in self.bar(): pass"
        tree = ast.parse(src)
        async_for = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFor))
        assert _iter_call_name(async_for.iter) == "bar"

    def test_returns_none_for_non_call(self) -> None:
        src = "async for x in items: pass"
        tree = ast.parse(src)
        async_for = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFor))
        assert _iter_call_name(async_for.iter) is None


class TestGetInlineAllowance:
    def test_returns_true_when_comment_present(self) -> None:
        lines = ["async for x in raw():  # lint: allow-raw-async-for - safe fixture"]
        assert _get_inline_allowance(lines, 1) is True

    def test_returns_false_when_comment_absent(self) -> None:
        lines = ["async for x in raw():"]
        assert _get_inline_allowance(lines, 1) is False

    def test_returns_false_for_out_of_range_line(self) -> None:
        lines: list[str] = []
        assert _get_inline_allowance(lines, 5) is False


class TestDirectAsyncForCollector:
    def test_collects_direct_async_for(self) -> None:
        src = """
async def f():
    async for x in items():
        pass
"""
        tree = ast.parse(src)
        func = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef))
        collector = _DirectAsyncForCollector()
        for child in ast.iter_child_nodes(func):
            collector.visit(child)
        assert len(collector.nodes) == 1

    def test_does_not_descend_into_nested_async_function(self) -> None:
        src = """
async def outer():
    async def inner():
        async for x in items():
            pass
"""
        tree = ast.parse(src)
        outer = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == "outer")
        collector = _DirectAsyncForCollector()
        for child in ast.iter_child_nodes(outer):
            collector.visit(child)
        assert len(collector.nodes) == 0

    def test_does_not_descend_into_sync_function(self) -> None:
        src = """
async def outer():
    def inner():
        async for x in items():
            pass
"""
        tree = ast.parse(src)
        outer = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef))
        collector = _DirectAsyncForCollector()
        for child in ast.iter_child_nodes(outer):
            collector.visit(child)
        assert len(collector.nodes) == 0


class TestCheckFile:
    def test_reports_violation_for_raw_async_for(self, tmp_path: Path) -> None:
        path = tmp_path / "provider.py"
        path.write_text(
            "async def stream():\n    async for chunk in upstream():\n        yield chunk\n",
            encoding="utf-8",
        )
        violations = check_file(path)
        assert len(violations) == 1
        assert "raw `async for`" in violations[0].message
        assert "stream" in violations[0].message

    def test_no_violation_when_timeout_guard_present(self, tmp_path: Path) -> None:
        path = tmp_path / "provider.py"
        path.write_text(
            "import asyncio\n"
            "async def stream():\n"
            "    async with asyncio.timeout(5):\n"
            "        async for chunk in upstream():\n"
            "            yield chunk\n",
            encoding="utf-8",
        )
        violations = check_file(path)
        assert violations == []

    def test_no_violation_for_safe_iter_source(self, tmp_path: Path) -> None:
        path = tmp_path / "provider.py"
        path.write_text(
            "async def stream():\n    async for chunk in iter_sse_events(resp):\n        yield chunk\n",
            encoding="utf-8",
        )
        violations = check_file(path)
        assert violations == []

    def test_no_violation_when_function_is_safe_source(self, tmp_path: Path) -> None:
        path = tmp_path / "provider.py"
        path.write_text(
            "async def iter_json_array_payloads():\n    async for chunk in raw():\n        yield chunk\n",
            encoding="utf-8",
        )
        violations = check_file(path)
        assert violations == []

    def test_no_violation_with_inline_allowance(self, tmp_path: Path) -> None:
        path = tmp_path / "provider.py"
        path.write_text(
            "async def stream():\n"
            "    async for chunk in upstream():  # lint: allow-raw-async-for - safe fixture\n"
            "        yield chunk\n",
            encoding="utf-8",
        )
        violations = check_file(path)
        assert violations == []


class TestMain:
    def test_returns_0_when_no_violations(self, tmp_path: Path) -> None:
        providers_dir = tmp_path / "filomesa" / "infrastructure" / "providers"
        providers_dir.mkdir(parents=True)
        (providers_dir / "safe_provider.py").write_text(
            "import asyncio\n"
            "async def stream():\n"
            "    async with asyncio.timeout(5):\n"
            "        async for c in raw():\n"
            "            yield c\n",
            encoding="utf-8",
        )
        import scripts.lint.py.providers.check_raw_provider_async_for as mod

        original = mod.TARGET_DIR
        try:
            mod.TARGET_DIR = providers_dir.relative_to(tmp_path)
            with patch("scripts.lint.py.providers.check_raw_provider_async_for.Path") as mock_path_cls:

                def _truediv(self: object, other: object) -> Path:
                    return tmp_path / str(other)

                mock_path_cls.return_value.__truediv__ = _truediv
                mock_path_cls(__file__).resolve.return_value.parent.parent = tmp_path
                assert main() == 0
        finally:
            mod.TARGET_DIR = original

    def test_returns_0_via_check_file_only_clean(self, tmp_path: Path) -> None:
        path = tmp_path / "provider.py"
        path.write_text(
            "import asyncio\n"
            "async def stream():\n"
            "    async with asyncio.timeout(5):\n"
            "        async for c in raw():\n"
            "            yield c\n",
            encoding="utf-8",
        )
        violations = check_file(path)
        assert violations == []

    def test_returns_violations_via_check_file(self, tmp_path: Path) -> None:
        path = tmp_path / "provider.py"
        path.write_text(
            "async def stream():\n    async for c in raw():\n        yield c\n",
            encoding="utf-8",
        )
        violations = check_file(path)
        assert len(violations) == 1

    def test_returns_2_when_target_dir_missing(self, tmp_path: Path) -> None:
        import scripts.lint.py.providers.check_raw_provider_async_for as mod

        original = mod.TARGET_DIR
        try:
            mod.TARGET_DIR = Path("nonexistent/path")
            with patch("scripts.lint.py.providers.check_raw_provider_async_for.Path") as mock_path_cls:

                def _truediv(s: object, o: object) -> Path:
                    return tmp_path / str(o)

                instance = mock_path_cls.return_value
                instance.__truediv__ = _truediv
                instance.resolve.return_value.parent.parent = tmp_path
                result = main()
        finally:
            mod.TARGET_DIR = original
        assert result == 2
