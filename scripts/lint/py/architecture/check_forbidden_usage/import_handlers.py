"""Import handling logic for forbidden usage detection."""

from __future__ import annotations

import ast
from pathlib import Path

from .models import Violation


class ImportHandlerMixin:
    """Mixin class providing import handling methods."""

    path: Path
    violations: list[Violation]
    abc_module_aliases: set[str]
    abc_class_aliases: set[str]
    typing_module_aliases: set[str]
    typing_extensions_module_aliases: set[str]
    os_module_aliases: set[str]
    subprocess_module_aliases: set[str]
    asyncio_module_aliases: set[str]
    direct_asyncio_create_task_aliases: set[str]
    direct_process_execution_aliases: dict[str, str]
    collections_module_aliases: set[str]
    dataclasses_module_aliases: set[str]
    dataclass_aliases: set[str]
    os_path_aliases: set[str]
    typed_dict_aliases: set[str]
    literal_aliases: set[str]
    mock_aliases: set[str]
    asyncmock_aliases: set[str]
    magicmock_aliases: set[str]
    protocol_aliases: set[str]
    forbidden_attribute_messages: dict[str, dict[str, str]]

    def _report(self, node: ast.AST, message: str) -> None:
        """Report a violation - must be implemented by subclass."""
        raise NotImplementedError("Subclass must implement _report")

    def _handle_import_alias(self, alias: ast.alias) -> None:
        alias_name = alias.asname or alias.name
        if alias.name == "abc":
            self.abc_module_aliases.add(alias_name)
        elif alias.name == "typing":
            self.typing_module_aliases.add(alias_name)
        elif alias.name == "typing_extensions":
            self.typing_extensions_module_aliases.add(alias_name)
        elif alias.name == "os":
            self.os_module_aliases.add(alias_name)
        elif alias.name == "asyncio":
            self.asyncio_module_aliases.add(alias_name)
        elif alias.name == "subprocess":
            self.subprocess_module_aliases.add(alias_name)
        elif alias.name == "collections":
            self.collections_module_aliases.add(alias_name)
        elif alias.name == "os.path":
            self._report(alias, "os.path is forbidden; use pathlib.Path.")
        elif alias.name == "dataclasses":
            self.dataclasses_module_aliases.add(alias_name)

    def _handle_abc_imports(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            if alias.name == "ABC":
                alias_name = alias.asname or alias.name
                self.abc_class_aliases.add(alias_name)
                self._report(alias, "Importing abc.ABC is not allowed; use typing.Protocol instead.")

    def _handle_dataclasses_imports(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            alias_name = alias.asname or alias.name
            if alias.name == "dataclass":
                self.dataclass_aliases.add(alias_name)
                self._report(alias, "dataclasses.dataclass is forbidden; use a Pydantic BaseModel instead.")

    def _handle_mock_imports(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            alias_name = alias.asname or alias.name
            if alias.name == "Mock":
                self.mock_aliases.add(alias_name)
            elif alias.name == "AsyncMock":
                self.asyncmock_aliases.add(alias_name)
            elif alias.name == "MagicMock":
                self.magicmock_aliases.add(alias_name)

    def _handle_typing_imports(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            if alias.name == "TYPE_CHECKING":
                self._report(
                    alias,
                    "typing.TYPE_CHECKING is forbidden; import modules unconditionally "
                    "or use string annotations with 'from __future__ import annotations'.",
                )
            elif alias.name == "AnyStr":
                self._report(alias, "typing.AnyStr is forbidden; use str, bytes, or str | bytes.")
            elif alias.name == "TypedDict":
                self.typed_dict_aliases.add(alias.asname or alias.name)
                self._report(alias, "typing.TypedDict is forbidden; use a Pydantic BaseModel.")
            elif alias.name == "NamedTuple":
                self._report(alias, "typing.NamedTuple is forbidden; use a frozen Pydantic BaseModel.")
            elif alias.name == "Literal":
                self.literal_aliases.add(alias.asname or alias.name)
                self._report(alias, "typing.Literal is forbidden; use enum.StrEnum.")
            elif alias.name == "Protocol":
                self.protocol_aliases.add(alias.asname or alias.name)

    def _handle_typing_extensions_imports(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            if alias.name == "TypedDict":
                self.typed_dict_aliases.add(alias.asname or alias.name)
                self._report(alias, "typing_extensions.TypedDict is forbidden; use a Pydantic BaseModel.")
            elif alias.name == "NamedTuple":
                self._report(alias, "typing_extensions.NamedTuple is forbidden; use a frozen Pydantic BaseModel.")
            elif alias.name == "Literal":
                self.literal_aliases.add(alias.asname or alias.name)
                self._report(alias, "typing_extensions.Literal is forbidden; use enum.StrEnum.")
            elif alias.name == "Self":
                self._report(alias, "typing_extensions.Self is forbidden; use typing.Self.")
            elif alias.name == "Never":
                self._report(alias, "typing_extensions.Never is forbidden; use typing.Never.")
            elif alias.name == "LiteralString":
                self._report(alias, "typing_extensions.LiteralString is forbidden; use typing.LiteralString.")
            elif alias.name == "override":
                self._report(alias, "typing_extensions.override is forbidden; use typing.override.")

    def _handle_os_imports(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            alias_name = alias.asname or alias.name
            if alias.name == "path":
                self.os_path_aliases.add(alias_name)
                self._report(alias, "os.path is forbidden; use pathlib.Path.")
            elif alias.name in {"system", "popen"} or alias.name.startswith("spawn"):
                self.direct_process_execution_aliases[alias_name] = f"os.{alias.name}"

    def _handle_os_path_imports(self, node: ast.ImportFrom) -> None:
        self._report(node, "os.path is forbidden; use pathlib.Path.")

    def _handle_subprocess_imports(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            if alias.name in {"run", "Popen", "call", "check_call", "check_output"}:
                self.direct_process_execution_aliases[alias.asname or alias.name] = f"subprocess.{alias.name}"

    def _handle_asyncio_imports(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            if alias.name == "create_task":
                self.direct_asyncio_create_task_aliases.add(alias.asname or alias.name)
            if alias.name in {"create_subprocess_exec", "create_subprocess_shell"}:
                self.direct_process_execution_aliases[alias.asname or alias.name] = f"asyncio.{alias.name}"

    def _handle_collections_imports(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            message = self.forbidden_attribute_messages["collections"].get(alias.name)
            if message:
                self._report(alias, message)
