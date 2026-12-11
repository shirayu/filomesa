"""Collects a scope-qualified map of declarations to their brand type name.

This is a side channel for `BlockingVisitor` (see backend_scanner.py): whenever the
visitor confirms that a Pydantic model field or FastAPI route parameter matches its
expected semantic identifier type, it can also feed that fact here. The resulting
map (`{ClassName}.{field}` or `{function_name}.{parameter}` -> typescript_type) is
the input for the OpenAPI `x-brand` injection step, so that step never has to
re-derive brand associations itself.
"""

from scripts.packages.semantic_types.models import SemanticTypesPolicy


class BrandMapCollector:
    def __init__(self, policy: SemanticTypesPolicy) -> None:
        self._brand_types = {
            str(item.python_type): str(item.typescript_type)
            for item in policy.identifiers
            if item.generate_frontend_brand and item.applies_to_backend
        }
        self.declarations: dict[str, str] = {}
        self.inheritance: dict[str, list[str]] = {}

    def record_property(self, class_name: str, field_name: str, python_type: str) -> None:
        self._record(f"{class_name}.{field_name}", python_type)

    def record_parameter(self, function_name: str, parameter_name: str, python_type: str) -> None:
        self._record(f"{function_name}.{parameter_name}", python_type)

    def record_inheritance(self, child_name: str, parent_name: str) -> None:
        parent_class = parent_name.split(".")[-1]
        self.inheritance.setdefault(child_name, []).append(parent_class)

    def resolve_inheritance(self) -> None:
        changed = True
        while changed:
            changed = False
            for child, parents in list(self.inheritance.items()):
                for parent in parents:
                    parent_prefix = f"{parent}."
                    parent_props = {
                        key[len(parent_prefix) :]: val
                        for key, val in self.declarations.items()
                        if key.startswith(parent_prefix)
                    }
                    for prop_name, brand in parent_props.items():
                        child_key = f"{child}.{prop_name}"
                        if child_key not in self.declarations:
                            self.declarations[child_key] = brand
                            changed = True

    def _record(self, key: str, python_type: str) -> None:
        typescript_type = self._brand_types.get(python_type)
        if typescript_type is not None:
            self.declarations[key] = typescript_type
