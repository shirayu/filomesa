"""Repository interface registry for interface segregation checks."""

import ast
import logging
from pathlib import Path


class RepositoryInterfaceRegistry:
    """Scan repository protocols and UnitOfWork properties from the domain layer."""

    def __init__(self, domain_path: Path, logger: logging.Logger):
        self.domain_path = domain_path
        self.logger = logger
        self.repository_interfaces: dict[str, list[str]] = {}
        self.uow_property_mapping: dict[str, str] = {}

    def scan(self) -> None:
        self._scan_repository_interfaces()
        self._scan_uow_properties()

    def _scan_repository_interfaces(self) -> None:
        repositories_path = self.domain_path / "repositories"
        if not repositories_path.exists():
            self.logger.warning(f"Repository directory not found: {repositories_path}")
            return

        for file_path in self._iter_repository_files(repositories_path):
            tree = self._parse_repository_file(file_path)
            if not tree:
                continue
            for interface_name, methods in self._iter_protocol_methods(tree):
                self.repository_interfaces[interface_name] = methods
                self.logger.debug(f"Found interface {interface_name} with {len(methods)} methods: {methods}")

    def _scan_uow_properties(self) -> None:
        uow_file = self.domain_path / "repositories" / "unit_of_work.py"
        if not uow_file.exists():
            self.logger.warning(f"UnitOfWork file not found: {uow_file}")
            return

        tree = self._parse_repository_file(uow_file)
        if not tree:
            return

        uow_interface = self._find_uow_interface_class(tree)
        if not uow_interface:
            return

        for item in self._iter_property_methods(uow_interface):
            self._register_uow_property(item)

    @staticmethod
    def _find_uow_interface_class(tree: ast.AST) -> ast.ClassDef | None:
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == "UnitOfWorkInterface":
                return node
        return None

    @staticmethod
    def _iter_property_methods(node: ast.ClassDef) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
        return [
            item
            for item in node.body
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            and any(isinstance(dec, ast.Name) and dec.id == "property" for dec in item.decorator_list)
        ]

    def _register_uow_property(self, item: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        if not item.returns:
            return

        interface_name = self._extract_interface_name_from_annotation(item.returns)
        if not interface_name or interface_name not in self.repository_interfaces:
            return

        self.uow_property_mapping[item.name] = interface_name
        self.logger.debug(f"Mapped UoW property {item.name} -> {interface_name}")

    def _extract_interface_name_from_annotation(self, annotation: ast.expr) -> str:
        if isinstance(annotation, ast.Name):
            return annotation.id
        if isinstance(annotation, ast.Attribute):
            return annotation.attr
        if isinstance(annotation, ast.Subscript):
            return self._extract_interface_name_from_annotation(annotation.value)
        return ""

    @staticmethod
    def _iter_repository_files(repositories_path: Path) -> list[Path]:
        return [file_path for file_path in repositories_path.glob("*.py") if file_path.name != "__init__.py"]

    def _parse_repository_file(self, file_path: Path) -> ast.AST | None:
        try:
            with file_path.open(encoding="utf-8") as file:
                content = file.read()
            return ast.parse(content, filename=str(file_path))
        except Exception as exc:
            self.logger.warning(f"Failed to parse {file_path}: {exc}")
            return None

    def _iter_protocol_methods(self, tree: ast.AST) -> list[tuple[str, list[str]]]:
        interfaces: list[tuple[str, list[str]]] = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            if not self._is_protocol_class(node):
                continue
            if node.name == "UnitOfWorkInterface":
                continue
            methods = self._collect_public_methods(node)
            if methods:
                interfaces.append((node.name, methods))
        return interfaces

    @staticmethod
    def _is_protocol_class(node: ast.ClassDef) -> bool:
        return any(
            (isinstance(base, ast.Name) and base.id == "Protocol")
            or (isinstance(base, ast.Attribute) and base.attr == "Protocol")
            for base in node.bases
        )

    @staticmethod
    def _collect_public_methods(node: ast.ClassDef) -> list[str]:
        methods: list[str] = []
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and not item.name.startswith("_"):
                methods.append(item.name)
        return methods
