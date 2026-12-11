"""Contract tests for semantic scalar test factories."""

from __future__ import annotations

import ast
from collections.abc import Callable
from pathlib import Path
from typing import get_type_hints

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.identifiers import ActionFence, SessionRevision, SettlementGeneration
from tests.factories import make_action_fence, make_session_revision, make_settlement_generation, semantic_values

SemanticFactory = Callable[[int], object]

_REPO_ROOT = Path(__file__).resolve().parents[3]
_FACTORY_IMPLEMENTATION_EXPECTATIONS: dict[str, tuple[str, str]] = {
    "make_session_revision": ("SessionRevision", "_SESSION_REVISION_ADAPTER"),
    "make_action_fence": ("ActionFence", "_ACTION_FENCE_ADAPTER"),
    "make_settlement_generation": ("SettlementGeneration", "_SETTLEMENT_GENERATION_ADAPTER"),
}
_FIELD_FACTORY_EXPECTATIONS: dict[str, str] = {
    "action_fence": "make_action_fence",
    "action_opened_revision": "make_session_revision",
    "base_revision": "make_session_revision",
    "expected_revision": "make_session_revision",
    "fence": "make_action_fence",
    "generation": "make_settlement_generation",
    "opened_revision": "make_session_revision",
    "revision": "make_session_revision",
    "session_revision": "make_session_revision",
    "settled_revision": "make_session_revision",
    "settlement_generation": "make_settlement_generation",
}
_REPRESENTATIVE_CONSUMER_EXPECTATIONS: tuple[tuple[Path, str, dict[str, str]], ...] = (
    (
        Path("tests/integration/test_durable_action_lifecycle_matrix.py"),
        "_terminal_settlement",
        {"revision": "make_session_revision", "generation": "make_settlement_generation"},
    ),
    (
        Path("tests/integration/test_durable_action_lifecycle_matrix.py"),
        "test_lifecycle_deadline_equality_allows_only_expiry",
        {"fence": "make_action_fence", "opened_revision": "make_session_revision"},
    ),
)

_FACTORY_CASES: tuple[tuple[str, SemanticFactory, int], ...] = (
    ("SessionRevision", make_session_revision, 1),
    ("ActionFence", make_action_fence, 2),
    ("SettlementGeneration", make_settlement_generation, 3),
)


def _factory_implementation_mapping(source: str) -> dict[str, tuple[str, str]]:
    tree = ast.parse(source)
    mapping: dict[str, tuple[str, str]] = {}
    for node in tree.body:
        if (
            not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            or node.name not in _FACTORY_IMPLEMENTATION_EXPECTATIONS
        ):
            continue
        returns = [item.value for item in ast.walk(node) if isinstance(item, ast.Return) and item.value is not None]
        if len(returns) != 1 or not isinstance(node.returns, ast.AST):
            continue
        return_call = returns[0]
        if not isinstance(return_call, ast.Call) or not isinstance(return_call.func, ast.Attribute):
            continue
        if return_call.func.attr != "validate_python" or not isinstance(return_call.func.value, ast.Name):
            continue
        mapping[node.name] = (ast.unparse(node.returns), return_call.func.value.id)
    return mapping


def _consumer_keyword_mapping(source: str, function_name: str) -> dict[str, str]:
    tree = ast.parse(source)
    function = next(
        (
            node
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function_name
        ),
        None,
    )
    if function is None:
        return {}
    mapping: dict[str, str] = {}
    for node in ast.walk(function):
        if not isinstance(node, ast.Call):
            continue
        for keyword in node.keywords:
            value = keyword.value
            if (
                keyword.arg in _FIELD_FACTORY_EXPECTATIONS
                and isinstance(value, ast.Call)
                and isinstance(value.func, ast.Name)
                and value.func.id in _FACTORY_IMPLEMENTATION_EXPECTATIONS
            ):
                mapping[keyword.arg] = value.func.id
    return mapping


def _all_keyword_factory_mappings() -> list[tuple[Path, int, str, str]]:
    rows: list[tuple[Path, int, str, str]] = []
    for path in sorted((_REPO_ROOT / "tests").rglob("*.py")):
        if path == Path(__file__):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                continue
            if node.func.id not in _FACTORY_IMPLEMENTATION_EXPECTATIONS:
                continue
            parent = parents.get(node)
            if not isinstance(parent, ast.keyword) or parent.arg is None:
                continue
            rows.append((path.relative_to(_REPO_ROOT), node.lineno, parent.arg, node.func.id))
    return rows


def test_factory_exports_cover_the_independent_required_target_set() -> None:
    assert frozenset(semantic_values.__all__) == frozenset(
        {
            "make_action_fence",
            "make_message_id",
            "make_release_generation",
            "make_session_revision",
            "make_settlement_generation",
            "make_wire_model_id",
            "make_write_epoch_id",
            "validate_message_id",
        }
    )


@pytest.mark.parametrize(("target", "factory", "value"), _FACTORY_CASES)
def test_factory_returns_validated_semantic_value(target: str, factory: SemanticFactory, value: int) -> None:
    del target
    assert factory(value) == value


@pytest.mark.parametrize("factory", [make_session_revision, make_action_fence, make_settlement_generation])
def test_factory_accepts_values_above_the_lower_boundary(factory: SemanticFactory) -> None:
    value = 1_000_000_000
    assert factory(value) == value


@pytest.mark.parametrize(("target", "factory", "value"), _FACTORY_CASES)
def test_factory_rejects_values_below_the_owned_lower_boundary(
    target: str, factory: SemanticFactory, value: int
) -> None:
    del target, value
    with pytest.raises(ValidationError):
        factory(0)


def test_factory_return_annotations_keep_the_semantic_aliases() -> None:
    assert get_type_hints(make_session_revision, include_extras=True)["return"] == SessionRevision
    assert get_type_hints(make_action_fence, include_extras=True)["return"] == ActionFence
    assert get_type_hints(make_settlement_generation, include_extras=True)["return"] == SettlementGeneration


def test_factory_implementation_matches_the_independent_literal_mapping() -> None:
    source = Path(semantic_values.__file__).read_text(encoding="utf-8")

    assert _factory_implementation_mapping(source) == _FACTORY_IMPLEMENTATION_EXPECTATIONS


def test_all_direct_keyword_consumers_match_the_independent_field_mapping() -> None:
    rows = _all_keyword_factory_mappings()

    assert rows
    assert all(_FIELD_FACTORY_EXPECTATIONS[field] == factory for _, _, field, factory in rows)


@pytest.mark.parametrize(("path", "function_name", "expected"), _REPRESENTATIVE_CONSUMER_EXPECTATIONS)
def test_representative_consumer_mapping_matches_literal_expectation(
    path: Path, function_name: str, expected: dict[str, str]
) -> None:
    source = (_REPO_ROOT / path).read_text(encoding="utf-8")

    assert _consumer_keyword_mapping(source, function_name) == expected
