"""Annotation helpers for backend semantic type scanning."""

import ast
from collections.abc import Callable

NameResolver = Callable[[ast.AST], str]


def contains_primitive(annotation: ast.AST | None, imports: dict[str, str], name_of: NameResolver) -> bool:
    if annotation is None:
        return False
    for item in ast.walk(annotation):
        name = name_of(item)
        resolved = imports.get(name, name)
        if resolved in {"str", "int", "float", "UUID", "uuid.UUID"}:
            return True
    return False


def contains_type(annotation: ast.AST, expected: str, imports: dict[str, str], name_of: NameResolver) -> bool:
    return any(imports.get(name_of(item), name_of(item)) == expected for item in ast.walk(annotation))


def explicit_semantic_annotation_type(
    annotation: ast.AST,
    known_python_types: set[str],
    imports: dict[str, str],
    name_of: NameResolver,
) -> str | None:
    if any(
        isinstance(item, ast.Subscript) and name_of(item.value).split(".")[-1] in {"dict", "Dict"}
        for item in ast.walk(annotation)
    ):
        return None
    return next((t for t in known_python_types if contains_type(annotation, t, imports, name_of)), None)


def direct_annotation_type(annotation: ast.AST, name_of: NameResolver) -> str | None:
    name = name_of(annotation)
    if name:
        return name
    if not isinstance(annotation, ast.Subscript) or name_of(annotation.value) != "Annotated":
        return None
    slice_value = annotation.slice
    first_arg: ast.AST | None = None
    if isinstance(slice_value, ast.Tuple) and slice_value.elts:
        first_arg = slice_value.elts[0]
    return name_of(first_arg) if first_arg is not None else None
