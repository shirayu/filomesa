"""Closed acceptance-contract inventory for revision convergence E2E scenarios.

The manifest (``tests/e2e/fixtures/multi_tab_revision_convergence_scenarios.json``)
pins the five revision-convergence rows as an independent oracle: scenario identity,
the closed ``event``/``recovery``/``mutation``/``revision_source`` vocabulary, the
expected-outcome fields, and the selector/production-source bindings a reviewed test
consumer must exercise. Unlike a schema-only manifest, this check proves every field
is *consumed* by finding the reviewed test function's row-scoped statement block
(``<var> = scenarios["<scenario_id>"]`` through the next such assignment) and
requiring each field's exact literal value to be asserted there, so changing a row
value without updating that row's own assertions fails closed even when another row
happens to assert the same literal. It also proves the selector inventory is closed
in both directions: every registered selector must appear in the consumer and its
production source, and every ``get_by_test_id`` literal used by the consumer must be
a registered selector.
"""

from __future__ import annotations

import ast
import json
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from scripts.packages.test_quality.repo_root import repo_root
from scripts.packages.test_quality.schema_errors import error_location as _location
from scripts.packages.test_quality.violation import Violation

DEFAULT_MANIFEST_PATH = Path("tests/e2e/fixtures/multi_tab_revision_convergence_scenarios.json")
DEFAULT_CONSUMER_PATH = Path("tests/e2e/multi_tab/test_multi_tab_revision_convergence.py")
DEFAULT_CONSUMER_FUNCTION = "test_revision_convergence_acceptance_scenarios"

REQUIRED_SCENARIO_IDS = frozenset(
    {
        "event-immediate-mutation",
        "pending-mutation",
        "accepted-apply-mutation",
        "conflict-recovery-no-retry",
        "title-only-after-graph-hint-loss",
    }
)


class ConvergenceEvent(StrEnum):
    NONE = "none"
    CHAT_SESSION_CHANGED = "chat-session-changed"
    TITLE_UPDATED = "title-updated"


class ConvergenceRecovery(StrEnum):
    RUNTIME_HISTORY = "runtime-history"
    PENDING_REMOTE_PRESENTATION = "pending-remote-presentation"
    CONFLICT_CANONICAL_RECOVERY = "409-canonical-recovery"
    RUNTIME_HISTORY_WITH_GRAPH_DIFFERENCE = "runtime-history-with-graph-difference"


class ConvergenceMutation(StrEnum):
    SEND_MESSAGE = "send-message"
    TITLE_UPDATE = "title-update"


class RevisionSource(StrEnum):
    RUNTIME_HISTORY_RECOVERY = "runtime-history-recovery"
    ACCEPTED_APPLY = "accepted-apply"
    CANONICAL_RECOVERY = "canonical-recovery"


class SelectorBinding(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    selector: str = Field(min_length=1)
    production_source: Path


class ScenarioRow(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    scenario_id: str = Field(min_length=1)
    event: ConvergenceEvent
    recovery: ConvergenceRecovery
    mutation: ConvergenceMutation
    revision_source: RevisionSource
    expected: dict[str, bool | int | str] = Field(min_length=1)
    selector_bindings: tuple[SelectorBinding, ...] = Field(min_length=1)


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int = 1
    production_sources: tuple[Path, ...] = Field(min_length=1)
    scenarios: tuple[ScenarioRow, ...] = Field(min_length=1)

    @field_validator("version")
    @classmethod
    def _validate_version(cls, value: int) -> int:
        if value != 1:
            raise ValueError("revision convergence scenario manifest version must be 1")
        return value


def run_check(
    root: Path | None = None,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    consumer_path: Path = DEFAULT_CONSUMER_PATH,
    consumer_function: str = DEFAULT_CONSUMER_FUNCTION,
) -> list[Violation]:
    """Validate the closed revision convergence scenario manifest and its consumer."""
    root_path = root or repo_root()
    manifest_absolute_path = root_path / manifest_path
    if not manifest_absolute_path.exists():
        return [Violation(manifest_path, 1, 1, "revision convergence scenario manifest is missing")]

    try:
        payload = json.loads(manifest_absolute_path.read_text(encoding="utf-8"))
        manifest = Manifest.model_validate(payload)
    except json.JSONDecodeError as exc:
        return [Violation(manifest_path, exc.lineno, exc.colno, f"invalid JSON: {exc.msg}")]
    except ValidationError as exc:
        return _validation_violations(manifest_path, exc)

    violations: list[Violation] = []
    violations.extend(_missing_required_scenario_violations(manifest_path, manifest))
    violations.extend(_duplicate_scenario_violations(manifest_path, manifest))
    violations.extend(_production_source_violations(root_path, manifest_path, manifest))

    consumer_absolute_path = root_path / consumer_path
    if not consumer_absolute_path.is_file():
        violations.append(Violation(consumer_path, 1, 1, f"evidence test consumer {consumer_path} does not exist"))
        return violations

    try:
        tree = ast.parse(consumer_absolute_path.read_text(encoding="utf-8"), filename=str(consumer_path))
    except SyntaxError as exc:
        return [
            *violations,
            Violation(consumer_path, exc.lineno or 1, exc.offset or 1, f"cannot parse evidence file: {exc.msg}"),
        ]

    function = _find_test_function(tree, consumer_function)
    if function is None:
        violations.append(Violation(consumer_path, 1, 1, f"evidence test function {consumer_function} is missing"))
        return violations

    scenario_blocks = _scenario_source_blocks(function)
    consumer_selectors = _consumer_test_ids(tree)
    registered_selectors: set[str] = set()
    for row in manifest.scenarios:
        block = scenario_blocks.get(row.scenario_id)
        if block is None:
            violations.append(
                Violation(
                    consumer_path,
                    function.lineno,
                    function.col_offset + 1,
                    f"{row.scenario_id}: scenario id is not consumed by {function.name}",
                )
            )
        else:
            violations.extend(_row_field_consumption_violations(consumer_path, function, row, block))
        violations.extend(_row_selector_violations(root_path, consumer_path, function, row, consumer_selectors))
        registered_selectors.update(binding.selector for binding in row.selector_bindings)

    unregistered = sorted(consumer_selectors - registered_selectors)
    violations.extend(
        Violation(
            consumer_path,
            function.lineno,
            function.col_offset + 1,
            f"consumer selector {selector} is not registered in any scenario's selector_bindings",
        )
        for selector in unregistered
    )
    return violations


def _validation_violations(path: Path, exc: ValidationError) -> list[Violation]:
    return [
        Violation(
            path,
            1,
            1,
            f"revision convergence scenario manifest schema violation at {_location(error)}: {error['msg']}",
        )
        for error in exc.errors()
    ]


def _missing_required_scenario_violations(path: Path, manifest: Manifest) -> list[Violation]:
    ids = {row.scenario_id for row in manifest.scenarios}
    missing = sorted(REQUIRED_SCENARIO_IDS - ids)
    if not missing:
        return []
    return [Violation(path, 1, 1, f"missing required revision convergence scenario ids: {missing}")]


def _duplicate_scenario_violations(path: Path, manifest: Manifest) -> list[Violation]:
    seen: set[str] = set()
    violations: list[Violation] = []
    for row in manifest.scenarios:
        if row.scenario_id in seen:
            violations.append(Violation(path, 1, 1, f"duplicate revision convergence scenario id: {row.scenario_id}"))
        seen.add(row.scenario_id)
    return violations


def _production_source_violations(root: Path, manifest_path: Path, manifest: Manifest) -> list[Violation]:
    violations: list[Violation] = []
    for source in manifest.production_sources:
        if source.is_absolute() or ".." in source.parts:
            violations.append(Violation(source, 1, 1, "production source must be repository-relative"))
            continue
        if not (root / source).is_file():
            violations.append(Violation(manifest_path, 1, 1, f"production source does not exist: {source}"))
    return violations


def _row_field_consumption_violations(
    path: Path, function: ast.FunctionDef | ast.AsyncFunctionDef, row: ScenarioRow, block: ast.Module
) -> list[Violation]:
    violations: list[Violation] = []
    asserted_values = _asserted_subscript_values(block)
    for field_name, field_value in (
        ("event", row.event.value),
        ("recovery", row.recovery.value),
        ("mutation", row.mutation.value),
        ("revision_source", row.revision_source.value),
    ):
        if asserted_values.get(field_name, object()) != field_value:
            violations.append(
                Violation(
                    path,
                    function.lineno,
                    function.col_offset + 1,
                    f"{row.scenario_id}: {field_name} value {field_value!r} is not consumed by {function.name}",
                )
            )
    for expected_key, expected_value in row.expected.items():
        if asserted_values.get(expected_key, object()) != expected_value:
            violations.append(
                Violation(
                    path,
                    function.lineno,
                    function.col_offset + 1,
                    f"{row.scenario_id}: expected field {expected_key!r} value {expected_value!r} "
                    f"is not consumed by {function.name}",
                )
            )
    return violations


def _asserted_subscript_values(block: ast.Module) -> dict[str, bool | int | str]:
    """Map ``<name>["<key>"] == <literal>`` assertions to their asserted literal."""
    values: dict[str, bool | int | str] = {}
    for node in ast.walk(block):
        if not isinstance(node, ast.Compare) or len(node.ops) != 1 or not isinstance(node.ops[0], ast.Eq):
            continue
        left, right = node.left, node.comparators[0]
        subscript, literal = (left, right) if isinstance(left, ast.Subscript) else (right, left)
        if not isinstance(subscript, ast.Subscript) or not isinstance(literal, ast.Constant):
            continue
        if not isinstance(subscript.slice, ast.Constant) or not isinstance(subscript.slice.value, str):
            continue
        if not isinstance(literal.value, bool | int | str):
            continue
        values[subscript.slice.value] = literal.value
    return values


def _row_selector_violations(
    root: Path,
    consumer_path: Path,
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    row: ScenarioRow,
    consumer_selectors: set[str],
) -> list[Violation]:
    violations: list[Violation] = []
    seen: set[str] = set()
    for binding in row.selector_bindings:
        if binding.selector in seen:
            violations.append(
                Violation(consumer_path, 1, 1, f"{row.scenario_id}: duplicate stable selector {binding.selector}")
            )
        seen.add(binding.selector)
        if binding.selector not in consumer_selectors:
            violations.append(
                Violation(
                    consumer_path,
                    function.lineno,
                    function.col_offset + 1,
                    f"{row.scenario_id}: stable selector {binding.selector} is missing from {function.name}",
                )
            )
        violations.extend(_production_selector_violations(root, row, binding))
    return violations


def _production_selector_violations(root: Path, row: ScenarioRow, binding: SelectorBinding) -> list[Violation]:
    if binding.production_source.is_absolute() or ".." in binding.production_source.parts:
        return [
            Violation(
                binding.production_source, 1, 1, f"{row.scenario_id}: production source must be repository-relative"
            )
        ]
    source_path = root / binding.production_source
    if not source_path.is_file():
        return [Violation(binding.production_source, 1, 1, f"{row.scenario_id}: production source does not exist")]
    if f'data-testid="{binding.selector}"' not in source_path.read_text(encoding="utf-8"):
        return [
            Violation(
                binding.production_source,
                1,
                1,
                f"{row.scenario_id}: production source is missing data-testid {binding.selector}",
            )
        ]
    return []


def _consumer_test_ids(tree: ast.AST) -> set[str]:
    return {
        node.args[0].value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "get_by_test_id"
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, str)
    }


def _scenario_source_blocks(function: ast.FunctionDef | ast.AsyncFunctionDef) -> dict[str, ast.Module]:
    """Map each ``scenarios["<scenario_id>"]``-assigned variable to its owned statement block.

    A block starts at the assignment statement and runs until the next such assignment
    (or the end of the function), so each row's field/expected assertions are checked
    against only the statements that scope to that row's variable, not the whole
    function. This keeps a mutation on one row from being masked by another row that
    happens to share a field value.
    """
    anchors: list[tuple[int, str]] = []
    for index, statement in enumerate(function.body):
        scenario_id = _assigned_scenario_id(statement)
        if scenario_id is None:
            continue
        anchors.append((index, scenario_id))

    blocks: dict[str, ast.Module] = {}
    for position, (start_index, scenario_id) in enumerate(anchors):
        end_index = anchors[position + 1][0] if position + 1 < len(anchors) else len(function.body)
        block_statements = function.body[start_index:end_index]
        blocks[scenario_id] = ast.Module(body=block_statements, type_ignores=[])
    return blocks


def _assigned_scenario_id(statement: ast.stmt) -> str | None:
    if not isinstance(statement, ast.Assign) or not isinstance(statement.value, ast.Subscript):
        return None
    subscript = statement.value
    if not isinstance(subscript.value, ast.Name) or subscript.value.id != "scenarios":
        return None
    if not isinstance(subscript.slice, ast.Constant) or not isinstance(subscript.slice.value, str):
        return None
    return subscript.slice.value


def _find_test_function(tree: ast.AST, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == name:
            return node
    return None
