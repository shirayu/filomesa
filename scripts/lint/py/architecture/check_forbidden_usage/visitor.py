"""AST visitor for detecting forbidden usage patterns."""

from __future__ import annotations

import ast
from pathlib import Path

from .attribute_handlers import AttributeHandlerMixin
from .call_handlers import CallHandlerMixin
from .import_handlers import ImportHandlerMixin
from .models import Violation


class ForbiddenUsageVisitor(ImportHandlerMixin, AttributeHandlerMixin, CallHandlerMixin, ast.NodeVisitor):
    """Detect forbidden usage patterns in a Python module."""

    def __init__(self, path: Path, *, allow_print: bool = False, is_test_file: bool = False):
        self.path = path
        self.violations: list[Violation] = []
        self.allow_print = allow_print
        self.is_test_file = is_test_file
        self.is_e2e_test_file = "tests/e2e/" in str(path)
        self.abc_module_aliases: set[str] = set()
        self.abc_class_aliases: set[str] = {"ABC"}
        self.typing_module_aliases: set[str] = {"typing"}
        self.typing_extensions_module_aliases: set[str] = {"typing_extensions"}
        self.os_module_aliases: set[str] = {"os"}
        self.subprocess_module_aliases: set[str] = {"subprocess"}
        self.asyncio_module_aliases: set[str] = {"asyncio"}
        self.direct_asyncio_create_task_aliases: set[str] = set()
        self.direct_process_execution_aliases: dict[str, str] = {}
        self.collections_module_aliases: set[str] = {"collections"}
        self.dataclasses_module_aliases: set[str] = {"dataclasses"}
        self.dataclass_aliases: set[str] = {"dataclass"}
        self.os_path_aliases: set[str] = set()
        self.typed_dict_aliases: set[str] = {"TypedDict"}
        self.literal_aliases: set[str] = {"Literal"}
        self.mock_aliases: set[str] = set()
        self.asyncmock_aliases: set[str] = set()
        self.magicmock_aliases: set[str] = set()
        self.protocol_aliases: set[str] = {"Protocol"}
        self.current_class_is_protocol = False
        self.forbidden_attribute_messages: dict[str, dict[str, str]] = {
            "typing": {
                "AnyStr": "typing.AnyStr is forbidden; use str, bytes, or str | bytes.",
                "TypedDict": "typing.TypedDict is forbidden; use a Pydantic BaseModel.",
                "NamedTuple": "typing.NamedTuple is forbidden; use a frozen Pydantic BaseModel.",
                "Literal": "typing.Literal is forbidden; use enum.StrEnum.",
            },
            "typing_extensions": {
                "TypedDict": "typing_extensions.TypedDict is forbidden; use a Pydantic BaseModel.",
                "NamedTuple": "typing_extensions.NamedTuple is forbidden; use a frozen Pydantic BaseModel.",
                "Literal": "typing_extensions.Literal is forbidden; use enum.StrEnum.",
                "Self": "typing_extensions.Self is forbidden; use typing.Self.",
                "Never": "typing_extensions.Never is forbidden; use typing.Never.",
                "LiteralString": "typing_extensions.LiteralString is forbidden; use typing.LiteralString.",
                "override": "typing_extensions.override is forbidden; use typing.override.",
            },
            "os": {
                "path": "os.path is forbidden; use pathlib.Path.",
            },
            "collections": {
                "namedtuple": "collections.namedtuple is forbidden; use a frozen Pydantic BaseModel.",
                "Mapping": "collections.Mapping is forbidden; import from collections.abc instead.",
                "MutableMapping": "collections.MutableMapping is forbidden; import from collections.abc instead.",
                "Sequence": "collections.Sequence is forbidden; import from collections.abc instead.",
                "MutableSequence": "collections.MutableSequence is forbidden; import from collections.abc instead.",
                "Set": "collections.Set is forbidden; import from collections.abc instead.",
                "MutableSet": "collections.MutableSet is forbidden; import from collections.abc instead.",
                "Iterable": "collections.Iterable is forbidden; import from collections.abc instead.",
                "Iterator": "collections.Iterator is forbidden; import from collections.abc instead.",
                "Callable": "collections.Callable is forbidden; import from collections.abc instead.",
            },
        }

    def visit_Import(self, node: ast.Import) -> None:  # noqa: N802 - ast API naming
        for alias in node.names:
            self._handle_import_alias(alias)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:  # noqa: N802 - ast API naming
        if node.module is None:
            return
        handlers = {
            "abc": self._handle_abc_imports,
            "dataclasses": self._handle_dataclasses_imports,
            "unittest.mock": self._handle_mock_imports,
            "typing": self._handle_typing_imports,
            "typing_extensions": self._handle_typing_extensions_imports,
            "asyncio": self._handle_asyncio_imports,
            "os": self._handle_os_imports,
            "os.path": self._handle_os_path_imports,
            "subprocess": self._handle_subprocess_imports,
            "collections": self._handle_collections_imports,
        }
        handler = handlers.get(node.module)
        if handler:
            handler(node)
        self.generic_visit(node)

    def visit_Global(self, node: ast.Global) -> None:  # noqa: N802 - ast API naming
        for name in node.names:
            self._report(
                node,
                f"global statements are forbidden (found '{name}'); "
                "store shared state via dependency injection or request.app.state instead.",
            )
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:  # noqa: N802 - ast API naming
        """Check function definitions in Protocol classes."""
        if self.current_class_is_protocol:
            self._check_protocol_method_ellipsis(node)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:  # noqa: N802 - ast API naming
        """Check async function definitions in Protocol classes."""
        self.visit_FunctionDef(node)

    def _check_protocol_method_ellipsis(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        """Ensure Protocol method with ... has '# pragma: no cover' comment."""
        # Check if method body is just an Ellipsis
        if len(node.body) != 1:
            return
        stmt = node.body[0]
        if not isinstance(stmt, ast.Expr):
            return
        if not isinstance(stmt.value, ast.Constant) or stmt.value.value is not ...:
            return

        # Method has ellipsis - check for pragma comment
        try:
            source_lines = self.path.read_text(encoding="utf-8").splitlines()
            ellipsis_line = source_lines[stmt.lineno - 1]
            if "# pragma: no cover" not in ellipsis_line:
                self._report(
                    stmt,
                    "Protocol method with ... must have '# pragma: no cover' comment on the same line.",
                )
        except IndexError, UnicodeDecodeError:  # pragma: no cover
            pass

    def _report(self, node: ast.AST, message: str) -> None:
        """Report a violation."""
        lineno = getattr(node, "lineno", 1)
        col_offset = getattr(node, "col_offset", 0)
        self.violations.append(Violation(path=self.path, lineno=lineno, col_offset=col_offset, message=message))
