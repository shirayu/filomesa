"""Extract live Python ``typing.cast`` sites for policy validation."""

from __future__ import annotations

import ast
import hashlib
from collections import Counter
from enum import StrEnum
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from scripts.packages.cast_inventory.python_bindings import binding_for, build_scopes

PYTHON_ROOTS = (Path("filomesa"), Path("tests"), Path("scripts"))


class Category(StrEnum):
    SQLALCHEMY = "sqlalchemy"
    RAW_ROW = "raw_row"
    PYDANTIC_VALIDATOR = "pydantic_validator"
    EXTERNAL_JSON = "external_json"
    SEMANTIC_TEST = "semantic_test"
    PROTOCOL_DOUBLE = "protocol_double"
    DI_SINGLETON = "di_singleton"
    SCRIPT_TOOLING = "script_tooling"
    TEST_NARROWING = "test_narrowing"
    PRODUCTION_NARROWING = "production_narrowing"
    UNRESOLVED = "unresolved"


PYTHON_CATEGORIES = frozenset(category.value for category in Category)


class Disposition(StrEnum):
    ALLOWED = "allowed"
    FORBIDDEN = "forbidden"


class ExtractorCategoryContract(BaseModel):
    model_config = ConfigDict(frozen=True)

    owner_item: str
    disposition: Disposition


EXTRACTOR_CATEGORY_CONTRACTS: Final[tuple[tuple[Category, ExtractorCategoryContract], ...]] = (
    (Category.SQLALCHEMY, ExtractorCategoryContract(owner_item="CAST-INVENTORY", disposition=Disposition.ALLOWED)),
    (Category.RAW_ROW, ExtractorCategoryContract(owner_item="CAST-INVENTORY", disposition=Disposition.ALLOWED)),
    (
        Category.PYDANTIC_VALIDATOR,
        ExtractorCategoryContract(owner_item="CAST-INVENTORY", disposition=Disposition.ALLOWED),
    ),
    (Category.EXTERNAL_JSON, ExtractorCategoryContract(owner_item="CAST-INVENTORY", disposition=Disposition.ALLOWED)),
    (
        Category.SEMANTIC_TEST,
        ExtractorCategoryContract(owner_item="PY-SEM-MIGRATION", disposition=Disposition.FORBIDDEN),
    ),
    (
        Category.PROTOCOL_DOUBLE,
        ExtractorCategoryContract(owner_item="PY-PROTOCOL-DOUBLE", disposition=Disposition.FORBIDDEN),
    ),
    (Category.DI_SINGLETON, ExtractorCategoryContract(owner_item="PY-DI-GENERIC", disposition=Disposition.FORBIDDEN)),
    (Category.SCRIPT_TOOLING, ExtractorCategoryContract(owner_item="CAST-INVENTORY", disposition=Disposition.ALLOWED)),
    (
        Category.TEST_NARROWING,
        ExtractorCategoryContract(owner_item="PY-TEST-NARROW", disposition=Disposition.FORBIDDEN),
    ),
    (
        Category.PRODUCTION_NARROWING,
        ExtractorCategoryContract(owner_item="PY-PROD-NARROW", disposition=Disposition.FORBIDDEN),
    ),
    (Category.UNRESOLVED, ExtractorCategoryContract(owner_item="CAST-INVENTORY", disposition=Disposition.ALLOWED)),
)


def extractor_category_contract(category: Category) -> ExtractorCategoryContract:
    matches = tuple(contract for candidate, contract in EXTRACTOR_CATEGORY_CONTRACTS if candidate is category)
    if len(matches) != 1:
        raise ValueError(f"extractor category contract is not unique: {category.value}")
    return matches[0]


class Site(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    category: Category
    disposition: Disposition
    enclosing_declaration: str = Field(min_length=1)
    fingerprint: str = Field(min_length=1)
    id: str = Field(min_length=1)
    ordinal: int = Field(ge=0)
    owner_item: str = Field(min_length=1)
    path: str = Field(min_length=1)
    provenance: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    source_evidence: str = Field(min_length=1)
    target: str = Field(min_length=1)


def _relative(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _target(node: ast.Call) -> str:
    return ast.unparse(node.args[0]) if node.args else "<missing>"


def _is_test(path: str) -> bool:
    return path.startswith("tests/") or "/test_" in path


def _enclosing_declarations(tree: ast.Module) -> dict[ast.AST, str]:
    result: dict[ast.AST, str] = {}

    def visit(node: ast.AST, enclosing: str) -> None:
        current = node.name if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else enclosing
        result[node] = current
        for child in ast.iter_child_nodes(node):
            visit(child, current)

    visit(tree, "<module>")
    return result


def _category(path: str, call: ast.Call, target: str, enclosing: str) -> Category:
    call_text = ast.unparse(call)
    if path.startswith("filomesa/infrastructure/database/"):
        return Category.RAW_ROW if "row[" in call_text or "scalar_" in call_text else Category.SQLALCHEMY
    if "model_validator" in enclosing or "validator" in enclosing.lower():
        return Category.PYDANTIC_VALIDATOR
    if _is_test(path) and any(token in target for token in ("Revision", "Fence", "Generation", "Id", "ID")):
        return Category.SEMANTIC_TEST
    if _is_test(path) and (
        "Mock" in call_text or "Protocol" in target or "Interface" in target or "Repository" in target
    ):
        return Category.PROTOCOL_DOUBLE
    if "_get_state_singleton" in call_text:
        return Category.DI_SINGLETON
    if any(token in call_text.lower() for token in ("payload", "json", ".get(", ".pop(")):
        return Category.EXTERNAL_JSON
    if path.startswith("scripts/"):
        return Category.SCRIPT_TOOLING
    if _is_test(path):
        return Category.TEST_NARROWING
    return Category.PRODUCTION_NARROWING


def extract_python_sites(root: Path) -> list[Site]:
    """Resolve lexical direct, alias, and qualified ``typing.cast`` calls from live source."""
    rows: list[Site] = []
    for source_root in PYTHON_ROOTS:
        directory = root / source_root
        if not directory.is_dir():
            continue
        for file_path in sorted(directory.rglob("*.py")):
            if "__pycache__" in file_path.parts:
                continue
            relative = _relative(root, file_path)
            try:
                tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=relative)
            except SyntaxError:
                contract = extractor_category_contract(Category.UNRESOLVED)
                rows.append(
                    Site(
                        category=Category.UNRESOLVED,
                        disposition=contract.disposition,
                        enclosing_declaration="<module>",
                        fingerprint="syntax-error",
                        id=f"python|{relative}|<module>|syntax-error|0",
                        ordinal=0,
                        owner_item=contract.owner_item,
                        path=relative,
                        provenance="syntax-error",
                        reason="source could not be parsed",
                        source_evidence="syntax-error",
                        target="<unresolved>",
                    )
                )
                continue
            scopes = build_scopes(tree)
            enclosing = _enclosing_declarations(tree)
            ordinals: Counter[str] = Counter()
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                binding = binding_for(node, scopes)
                if binding is None:
                    continue
                target = _target(node)
                declaration = enclosing[node]
                fingerprint = hashlib.sha256(
                    ast.dump(node, annotate_fields=False, include_attributes=False).encode()
                ).hexdigest()[:16]
                ordinal_key = f"{declaration}|{fingerprint}"
                ordinal = ordinals[ordinal_key]
                ordinals[ordinal_key] += 1
                category = (
                    Category.UNRESOLVED if binding == "unresolved" else _category(relative, node, target, declaration)
                )
                contract = extractor_category_contract(category)
                provenance = f"binding={binding}; callee={ast.unparse(node.func)}"
                rows.append(
                    Site(
                        category=category,
                        disposition=contract.disposition,
                        enclosing_declaration=declaration,
                        fingerprint=fingerprint,
                        id=f"python|{relative}|{declaration}|{fingerprint}|{ordinal}",
                        ordinal=ordinal,
                        owner_item=contract.owner_item,
                        path=relative,
                        provenance=provenance,
                        reason=f"{category.value} classification from AST binding and source context",
                        source_evidence=f"target={target}; {provenance}",
                        target=target,
                    )
                )
    return sorted(rows, key=lambda row: row.id)
