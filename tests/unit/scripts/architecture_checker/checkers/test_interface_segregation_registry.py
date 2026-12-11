"""Tests for RepositoryInterfaceRegistry."""

from __future__ import annotations

import logging
from pathlib import Path

from scripts.packages.architecture_checker.checkers._interface_segregation_registry import (
    RepositoryInterfaceRegistry,
)


def _make_logger() -> logging.Logger:
    return logging.getLogger("test_isr")


def _write_py(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


class TestScanRepositoryInterfaces:
    def test_scan_with_no_repositories_dir(self, tmp_path: Path) -> None:
        domain_path = tmp_path / "domain"
        domain_path.mkdir()
        registry = RepositoryInterfaceRegistry(domain_path, _make_logger())
        registry.scan()

        assert registry.repository_interfaces == {}
        assert registry.uow_property_mapping == {}

    def test_scan_finds_protocol_interfaces(self, tmp_path: Path) -> None:
        domain_path = tmp_path / "domain"
        repos_path = domain_path / "repositories"
        repos_path.mkdir(parents=True)

        _write_py(
            repos_path / "user_repo.py",
            """\
from typing import Protocol

class UserRepositoryInterface(Protocol):
    def get(self, user_id: str) -> None: ...
    def save(self, user: object) -> None: ...
    def _private(self) -> None: ...
""",
        )

        registry = RepositoryInterfaceRegistry(domain_path, _make_logger())
        registry.scan()

        assert "UserRepositoryInterface" in registry.repository_interfaces
        methods = registry.repository_interfaces["UserRepositoryInterface"]
        assert "get" in methods
        assert "save" in methods
        assert "_private" not in methods

    def test_scan_ignores_init_py(self, tmp_path: Path) -> None:
        domain_path = tmp_path / "domain"
        repos_path = domain_path / "repositories"
        repos_path.mkdir(parents=True)

        _write_py(
            repos_path / "__init__.py",
            """\
from typing import Protocol

class ShouldBeIgnored(Protocol):
    def method(self) -> None: ...
""",
        )

        registry = RepositoryInterfaceRegistry(domain_path, _make_logger())
        registry.scan()

        assert "ShouldBeIgnored" not in registry.repository_interfaces

    def test_scan_skips_non_protocol_classes(self, tmp_path: Path) -> None:
        domain_path = tmp_path / "domain"
        repos_path = domain_path / "repositories"
        repos_path.mkdir(parents=True)

        _write_py(
            repos_path / "base.py",
            """\
class NotAProtocol:
    def method(self) -> None: ...
""",
        )

        registry = RepositoryInterfaceRegistry(domain_path, _make_logger())
        registry.scan()

        assert "NotAProtocol" not in registry.repository_interfaces

    def test_scan_multiple_protocol_files(self, tmp_path: Path) -> None:
        domain_path = tmp_path / "domain"
        repos_path = domain_path / "repositories"
        repos_path.mkdir(parents=True)

        _write_py(
            repos_path / "repo_a.py",
            "from typing import Protocol\nclass AInterface(Protocol):\n    def find(self) -> None: ...\n",
        )
        _write_py(
            repos_path / "repo_b.py",
            "from typing import Protocol\nclass BInterface(Protocol):\n    def list(self) -> None: ...\n",
        )

        registry = RepositoryInterfaceRegistry(domain_path, _make_logger())
        registry.scan()

        assert "AInterface" in registry.repository_interfaces
        assert "BInterface" in registry.repository_interfaces

    def test_scan_handles_parse_error(self, tmp_path: Path) -> None:
        domain_path = tmp_path / "domain"
        repos_path = domain_path / "repositories"
        repos_path.mkdir(parents=True)

        bad_file = repos_path / "broken.py"
        bad_file.write_bytes(b"def \xff\xfe broken syntax")

        registry = RepositoryInterfaceRegistry(domain_path, _make_logger())
        registry.scan()

        assert "broken" not in registry.repository_interfaces


class TestScanUowProperties:
    def test_scan_excludes_unit_of_work_but_keeps_repository_property_mapping(self, tmp_path: Path) -> None:
        domain_path = tmp_path / "domain"
        repos_path = domain_path / "repositories"
        repos_path.mkdir(parents=True)

        _write_py(
            repos_path / "user_repo.py",
            "from typing import Protocol\nclass UserRepositoryInterface(Protocol):\n    def get(self) -> None: ...\n",
        )
        _write_py(
            repos_path / "unit_of_work.py",
            """\
from typing import Protocol

class UnitOfWorkInterface(Protocol):
    @property
    def users(self) -> UserRepositoryInterface: ...
    async def commit(self) -> None: ...
""",
        )

        registry = RepositoryInterfaceRegistry(domain_path, _make_logger())
        registry.scan()

        assert registry.repository_interfaces == {"UserRepositoryInterface": ["get"]}
        assert registry.uow_property_mapping == {"users": "UserRepositoryInterface"}

    def test_scan_uow_maps_property_to_interface(self, tmp_path: Path) -> None:
        domain_path = tmp_path / "domain"
        repos_path = domain_path / "repositories"
        repos_path.mkdir(parents=True)

        _write_py(
            repos_path / "user_repo.py",
            "from typing import Protocol\nclass UserRepositoryInterface(Protocol):\n    def get(self) -> None: ...\n",
        )
        _write_py(
            repos_path / "unit_of_work.py",
            """\
from typing import Protocol

class UnitOfWorkInterface(Protocol):
    @property
    def users(self) -> UserRepositoryInterface: ...
""",
        )

        registry = RepositoryInterfaceRegistry(domain_path, _make_logger())
        registry.scan()

        assert registry.uow_property_mapping.get("users") == "UserRepositoryInterface"

    def test_scan_uow_ignores_non_property_methods(self, tmp_path: Path) -> None:
        domain_path = tmp_path / "domain"
        repos_path = domain_path / "repositories"
        repos_path.mkdir(parents=True)

        _write_py(
            repos_path / "user_repo.py",
            "from typing import Protocol\nclass UserRepositoryInterface(Protocol):\n    def get(self) -> None: ...\n",
        )
        _write_py(
            repos_path / "unit_of_work.py",
            """\
from typing import Protocol

class UnitOfWorkInterface(Protocol):
    def commit(self) -> None: ...
    def rollback(self) -> None: ...
""",
        )

        registry = RepositoryInterfaceRegistry(domain_path, _make_logger())
        registry.scan()

        assert registry.uow_property_mapping == {}

    def test_scan_uow_missing_file(self, tmp_path: Path) -> None:
        domain_path = tmp_path / "domain"
        repos_path = domain_path / "repositories"
        repos_path.mkdir(parents=True)

        _write_py(
            repos_path / "some_repo.py",
            "from typing import Protocol\nclass SomeInterface(Protocol):\n    def do(self) -> None: ...\n",
        )

        registry = RepositoryInterfaceRegistry(domain_path, _make_logger())
        registry.scan()

        assert registry.uow_property_mapping == {}

    def test_scan_uow_no_uow_interface_class(self, tmp_path: Path) -> None:
        domain_path = tmp_path / "domain"
        repos_path = domain_path / "repositories"
        repos_path.mkdir(parents=True)

        _write_py(
            repos_path / "unit_of_work.py",
            "class NotUoW:\n    pass\n",
        )

        registry = RepositoryInterfaceRegistry(domain_path, _make_logger())
        registry.scan()

        assert registry.uow_property_mapping == {}

    def test_scan_uow_property_without_return_annotation(self, tmp_path: Path) -> None:
        domain_path = tmp_path / "domain"
        repos_path = domain_path / "repositories"
        repos_path.mkdir(parents=True)

        _write_py(
            repos_path / "unit_of_work.py",
            """\
from typing import Protocol

class UnitOfWorkInterface(Protocol):
    @property
    def users(self): ...
""",
        )

        registry = RepositoryInterfaceRegistry(domain_path, _make_logger())
        registry.scan()

        assert registry.uow_property_mapping == {}

    def test_scan_uow_property_return_not_in_registry(self, tmp_path: Path) -> None:
        domain_path = tmp_path / "domain"
        repos_path = domain_path / "repositories"
        repos_path.mkdir(parents=True)

        _write_py(
            repos_path / "unit_of_work.py",
            """\
from typing import Protocol

class UnitOfWorkInterface(Protocol):
    @property
    def users(self) -> UnknownInterface: ...
""",
        )

        registry = RepositoryInterfaceRegistry(domain_path, _make_logger())
        registry.scan()

        assert registry.uow_property_mapping == {}


class TestExtractInterfaceNameFromAnnotation:
    def _registry(self, tmp_path: Path) -> RepositoryInterfaceRegistry:
        domain_path = tmp_path / "domain"
        domain_path.mkdir()
        return RepositoryInterfaceRegistry(domain_path, _make_logger())

    def test_extract_attribute_annotation(self, tmp_path: Path) -> None:
        import ast

        registry = self._registry(tmp_path)
        node = ast.parse("x: module.MyInterface").body[0]
        assert isinstance(node, ast.AnnAssign)
        name = registry._extract_interface_name_from_annotation(node.annotation)
        assert name == "MyInterface"

    def test_extract_subscript_annotation(self, tmp_path: Path) -> None:
        import ast

        registry = self._registry(tmp_path)
        # Subscript recurses into .value, so Optional[X] -> "Optional"
        expr = ast.parse("Optional[SomeInterface]", mode="eval").body
        name = registry._extract_interface_name_from_annotation(expr)
        assert name == "Optional"

    def test_extract_unknown_annotation_returns_empty(self, tmp_path: Path) -> None:
        import ast

        registry = self._registry(tmp_path)
        expr = ast.parse("(1, 2)", mode="eval").body
        name = registry._extract_interface_name_from_annotation(expr)
        assert name == ""


class TestIsProtocolClass:
    def test_is_protocol_with_ast_name_base(self) -> None:
        import ast

        source = "from typing import Protocol\nclass MyProto(Protocol):\n    pass\n"
        tree = ast.parse(source)
        class_def = next(n for n in ast.walk(tree) if isinstance(n, ast.ClassDef))

        result = RepositoryInterfaceRegistry._is_protocol_class(class_def)

        assert result is True

    def test_is_not_protocol_without_base(self) -> None:
        import ast

        source = "class Plain:\n    pass\n"
        tree = ast.parse(source)
        class_def = next(n for n in ast.walk(tree) if isinstance(n, ast.ClassDef))

        result = RepositoryInterfaceRegistry._is_protocol_class(class_def)

        assert result is False

    def test_is_protocol_with_attribute_base(self) -> None:
        import ast

        source = "class MyProto(typing.Protocol):\n    pass\n"
        tree = ast.parse(source)
        class_def = next(n for n in ast.walk(tree) if isinstance(n, ast.ClassDef))

        result = RepositoryInterfaceRegistry._is_protocol_class(class_def)

        assert result is True
