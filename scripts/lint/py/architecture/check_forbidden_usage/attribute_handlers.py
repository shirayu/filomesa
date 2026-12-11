"""Attribute, base-class, and subscript handling logic for forbidden usage detection."""

from __future__ import annotations

import ast
from pathlib import Path

from .models import Violation


class AttributeHandlerMixin(ast.NodeVisitor):
    """Mixin class providing attribute/class-base/subscript handling methods."""

    path: Path
    violations: list[Violation]
    abc_module_aliases: set[str]
    abc_class_aliases: set[str]
    typing_module_aliases: set[str]
    typing_extensions_module_aliases: set[str]
    os_module_aliases: set[str]
    collections_module_aliases: set[str]
    dataclasses_module_aliases: set[str]
    dataclass_aliases: set[str]
    os_path_aliases: set[str]
    typed_dict_aliases: set[str]
    literal_aliases: set[str]
    protocol_aliases: set[str]
    current_class_is_protocol: bool
    forbidden_attribute_messages: dict[str, dict[str, str]]

    def _report(self, node: ast.AST, message: str) -> None:
        """Report a violation - must be implemented by subclass."""
        raise NotImplementedError("Subclass must implement _report")

    def visit_ClassDef(self, node: ast.ClassDef) -> None:  # noqa: N802 - ast API naming
        for base in node.bases:
            if self._is_forbidden_base(base):
                self._report(
                    base,
                    "Inherit from typing.Protocol rather than abc.ABC for interface definitions.",
                )
            elif self._is_forbidden_typed_dict_base(base):
                self._report(base, "TypedDict is forbidden; use a Pydantic BaseModel.")

        for decorator in node.decorator_list:
            if self._is_dataclass_decorator(decorator):
                self._report(
                    decorator,
                    "dataclasses.dataclass is forbidden; define a Pydantic BaseModel instead.",
                )

        # Track if this class inherits from Protocol
        old_protocol_state = self.current_class_is_protocol
        self.current_class_is_protocol = any(self._is_protocol_base(base) for base in node.bases)

        self.generic_visit(node)

        # Restore previous state
        self.current_class_is_protocol = old_protocol_state

    def visit_Attribute(self, node: ast.Attribute) -> None:  # noqa: N802 - ast API naming
        parts = self._flatten_attribute(node)
        if len(parts) == 2:
            self._handle_attribute_parts(parts, node)
        if parts and parts[0] in self.os_path_aliases:
            self._report(node, "os.path is forbidden; use pathlib.Path.")
        self.generic_visit(node)

    def _handle_attribute_parts(self, parts: list[str], node: ast.Attribute) -> None:
        module_alias, attribute = parts
        if module_alias in self.typing_module_aliases:
            message = self.forbidden_attribute_messages["typing"].get(attribute)
            if message:
                self._report(node, message)
        if module_alias in self.typing_extensions_module_aliases:
            message = self.forbidden_attribute_messages["typing_extensions"].get(attribute)
            if message:
                self._report(node, message)
        if module_alias in self.os_module_aliases and attribute == "path":
            self._report(node, "os.path is forbidden; use pathlib.Path.")
        if module_alias in self.collections_module_aliases:
            message = self.forbidden_attribute_messages["collections"].get(attribute)
            if message:
                self._report(node, message)

    def _is_forbidden_base(self, base: ast.expr) -> bool:
        if isinstance(base, ast.Name):
            return base.id in self.abc_class_aliases

        if isinstance(base, ast.Attribute):
            parts = self._flatten_attribute(base)
            if len(parts) >= 2 and parts[-1] == "ABC" and parts[0] in self.abc_module_aliases:
                return True
        return False

    def _is_forbidden_typed_dict_base(self, base: ast.expr) -> bool:
        if isinstance(base, ast.Attribute):
            parts = self._flatten_attribute(base)
            if len(parts) == 2:
                module_alias, attribute = parts
                if module_alias in self.typing_module_aliases and attribute == "TypedDict":
                    return True
                if module_alias in self.typing_extensions_module_aliases and attribute == "TypedDict":
                    return True
        if isinstance(base, ast.Name) and base.id in self.typed_dict_aliases:
            return True
        return False

    def _is_protocol_base(self, base: ast.expr) -> bool:
        """Check if a base class is typing.Protocol."""
        if isinstance(base, ast.Name):
            return base.id in self.protocol_aliases

        if isinstance(base, ast.Attribute):
            parts = self._flatten_attribute(base)
            if len(parts) == 2:
                module_alias, attribute = parts
                if module_alias in self.typing_module_aliases and attribute == "Protocol":
                    return True
        return False

    def _flatten_attribute(self, node: ast.Attribute) -> list[str]:
        parts: list[str] = []
        current: ast.expr | ast.Attribute = node
        while isinstance(current, ast.Attribute):
            parts.append(current.attr)
            current = current.value
        if isinstance(current, ast.Name):
            parts.append(current.id)
            parts.reverse()
            return parts
        return []

    def visit_Subscript(self, node: ast.Subscript) -> None:  # noqa: N802 - ast API naming
        if isinstance(node.value, ast.Name) and node.value.id in self.literal_aliases:
            self._report(node, "Literal is forbidden; use enum.StrEnum.")
        self.generic_visit(node)

    def _is_dataclass_decorator(self, decorator: ast.AST) -> bool:
        """Return True if the decorator refers to dataclasses.dataclass."""
        target = decorator
        if isinstance(target, ast.Call):
            target = target.func

        if isinstance(target, ast.Name):
            return target.id in self.dataclass_aliases

        if isinstance(target, ast.Attribute):
            parts = self._flatten_attribute(target)
            if len(parts) >= 2:
                module_name, attr_name = parts[0], parts[-1]
                return module_name in self.dataclasses_module_aliases and attr_name == "dataclass"

        return False
