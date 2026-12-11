"""AST helpers for interface segregation analysis."""

import ast
from collections import defaultdict

from pydantic import BaseModel, ConfigDict


class ClassInterfaceUsage(BaseModel):
    """Resolved interface usage for a single class."""

    model_config = ConfigDict(frozen=True)

    class_name: str
    interface_usage: dict[str, dict[str, int]]
    is_usecase: bool


class ClassVisitor(ast.NodeVisitor):
    """AST visitor that records repository interface usage inside classes."""

    def __init__(
        self,
        repository_interfaces: dict[str, list[str]],
        uow_property_mapping: dict[str, str],
        is_usecase: bool,
    ):
        self.repository_interfaces = repository_interfaces
        self.uow_property_mapping = uow_property_mapping
        self.is_usecase = is_usecase
        self.classes: list[ClassInterfaceUsage] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        usage = self._collect_usage(node)
        if usage:
            self.classes.append(usage)
        self.generic_visit(node)

    def _collect_usage(self, node: ast.ClassDef) -> ClassInterfaceUsage | None:
        param_interfaces = self._collect_parameter_interfaces(node)
        instance_interfaces = self._collect_instance_interfaces(node, param_interfaces)
        interface_usage = self._collect_method_usage(node, param_interfaces, instance_interfaces)
        if not interface_usage:
            return None
        return ClassInterfaceUsage(class_name=node.name, interface_usage=interface_usage, is_usecase=self.is_usecase)

    def _collect_parameter_interfaces(self, node: ast.ClassDef) -> dict[str, str]:
        param_interfaces: dict[str, str] = {}
        for method in self._iter_methods(node):
            for arg in method.args.args:
                annotation = arg.annotation
                if annotation:
                    type_name = self._extract_type_name(annotation)
                    if type_name in self.repository_interfaces:
                        param_interfaces[arg.arg] = type_name
        return param_interfaces

    def _collect_instance_interfaces(self, node: ast.ClassDef, param_interfaces: dict[str, str]) -> dict[str, str]:
        instance_interfaces: dict[str, str] = {}
        for method in self._iter_methods(node):
            for assign_node in ast.walk(method):
                if not isinstance(assign_node, ast.Assign):
                    continue
                for target in assign_node.targets:
                    interface_name = self._resolve_instance_interface(target, assign_node.value, param_interfaces)
                    if interface_name and isinstance(target, ast.Attribute):
                        instance_interfaces[target.attr] = interface_name

        for method in self._iter_methods(node):
            for node_item in ast.walk(method):
                if isinstance(node_item, ast.Attribute) and isinstance(node_item.value, ast.Attribute):
                    if (
                        isinstance(node_item.value.value, ast.Name)
                        and node_item.value.value.id == "self"
                        and node_item.value.attr in ["_uow", "uow"]
                    ):
                        resolved = self._resolve_uow_property_interface(node_item.attr)
                        if resolved:
                            instance_interfaces[f"_uow.{node_item.attr}"] = resolved

        return instance_interfaces

    def _collect_method_usage(
        self,
        node: ast.ClassDef,
        param_interfaces: dict[str, str],
        instance_interfaces: dict[str, str],
    ) -> dict[str, dict[str, int]]:
        interface_usage: defaultdict[str, dict[str, int]] = defaultdict(dict)
        for method in self._iter_methods(node):
            for call_node in self._iter_call_nodes(method):
                func = call_node.func
                if not isinstance(func, ast.Attribute):
                    continue
                caller_value = func.value
                if not isinstance(caller_value, (ast.Attribute, ast.Name)):
                    continue
                interface_name = self._resolve_interface_name(caller_value, param_interfaces, instance_interfaces)
                if interface_name and func.attr in self.repository_interfaces.get(interface_name, []):
                    method_counts = interface_usage.setdefault(interface_name, {})
                    method_counts[func.attr] = method_counts.get(func.attr, 0) + 1
        return dict(interface_usage)

    @staticmethod
    def _iter_call_nodes(method: ast.AST) -> list[ast.Call]:
        return [
            node for node in ast.walk(method) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        ]

    def _resolve_instance_interface(
        self,
        target: ast.expr,
        value: ast.expr,
        param_interfaces: dict[str, str],
    ) -> str | None:
        if not (isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name)):
            return None
        if target.value.id != "self":
            return None
        if not isinstance(value, ast.Name):
            return None
        return param_interfaces.get(value.id)

    def _resolve_interface_name(
        self,
        caller: ast.Attribute | ast.Name,
        param_interfaces: dict[str, str],
        instance_interfaces: dict[str, str],
    ) -> str | None:
        if isinstance(caller, ast.Name):
            return param_interfaces.get(caller.id)

        if isinstance(caller.value, ast.Attribute):
            if (
                isinstance(caller.value.value, ast.Name)
                and caller.value.value.id == "self"
                and caller.value.attr in ["_uow", "uow"]
            ):
                return self._resolve_uow_property_interface(caller.attr)

        if isinstance(caller.value, ast.Name) and caller.value.id == "self":
            attr_interface = instance_interfaces.get(caller.attr)
            if attr_interface:
                return attr_interface
            return self._resolve_uow_property_interface(caller.attr)
        return self._match_interface_by_attr(caller.attr)

    def _match_interface_by_attr(self, attr_name: str) -> str | None:
        for interface_name in self.repository_interfaces:
            interface_base = interface_name.replace("RepositoryInterface", "").replace("Repository", "")
            if attr_name.lower() == interface_base.lower():
                return interface_name
        return None

    def _resolve_uow_property_interface(self, property_name: str) -> str | None:
        return self.uow_property_mapping.get(property_name)

    @staticmethod
    def _iter_methods(node: ast.ClassDef) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
        return [item for item in node.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))]

    def _extract_type_name(self, annotation: ast.expr) -> str:
        if isinstance(annotation, ast.Name):
            return annotation.id
        if isinstance(annotation, ast.Attribute):
            return annotation.attr
        if isinstance(annotation, ast.Subscript):
            return self._extract_type_name(annotation.value)
        return ""
