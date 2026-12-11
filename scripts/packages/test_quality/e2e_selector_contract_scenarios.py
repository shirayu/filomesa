"""Closed browser-evidence inventory for reviewed E2E selector contracts."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from scripts.packages.test_quality.repo_root import repo_root
from scripts.packages.test_quality.violation import Violation

DEFAULT_MANIFEST_PATH = Path("config/lint/e2e-selector-contract-scenarios.json")
# regex: justified - extracts a data-testid value from a JSX attribute, whether a literal or a braced reference
_TEST_ID_ATTRIBUTE_PATTERN = re.compile(
    r"""data-testid\s*=\s*(?:
        (?P<literal_quote>["'])(?P<literal>[^"']+)(?P=literal_quote)
        |\{\s*(?P<braced_quote>["'])(?P<braced_literal>[^"']+)(?P=braced_quote)\s*\}
        |\{\s*(?P<reference_name>[A-Za-z_$][\w$]*)(?:\s*\[[^\]]+\])?\s*\}
    )""",
    re.VERBOSE,
)
# regex: justified - extracts the name and body of a `const X = { ... };` object-map source block
_OBJECT_MAP_PATTERN = re.compile(
    r"const\s+(?P<name>[A-Za-z_$][\w$]*)(?:\s*:[^=]+)?\s*=\s*\{(?P<body>.*?)\};",
    re.DOTALL,
)
# regex: justified - extracts `key: "value"` string literal entries from an object-map body
_OBJECT_MAP_LITERAL_PATTERN = re.compile(r"""\w+\s*:\s*(?P<quote>["'])(?P<value>[^"']+)(?P=quote)""")


class ScenarioRow(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    scenario_id: str = Field(min_length=1)
    path: Path
    test_function: str = Field(min_length=1)
    selector_bindings: tuple[SelectorBinding, ...] = Field(min_length=1)
    browser_evidence: str = Field(min_length=1)
    browser_evidence_source_fragments: tuple[str, ...] = Field(min_length=1)
    outcome: str = Field(min_length=1)
    outcome_source_fragments: tuple[str, ...] = Field(min_length=1)


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int
    scenarios: tuple[ScenarioRow, ...] = Field(min_length=1)


class SelectorBinding(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    selector: str = Field(min_length=1)
    production_source: Path


def run_check(root: Path | None = None, manifest_path: Path = DEFAULT_MANIFEST_PATH) -> list[Violation]:
    root_path = root or repo_root()
    manifest_file = root_path / manifest_path
    try:
        manifest = Manifest.model_validate_json(manifest_file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [Violation(manifest_path, 1, 1, "e2e selector contract manifest is missing")]
    except (json.JSONDecodeError, ValidationError) as exc:
        return [Violation(manifest_path, 1, 1, f"invalid e2e selector contract manifest: {exc}")]
    if manifest.version != 1:
        return [Violation(manifest_path, 1, 1, "e2e selector contract manifest version must be 1")]

    violations: list[Violation] = []
    seen: set[str] = set()
    for row in manifest.scenarios:
        if row.scenario_id in seen:
            violations.append(Violation(manifest_path, 1, 1, f"duplicate e2e selector scenario id: {row.scenario_id}"))
        seen.add(row.scenario_id)
        violations.extend(_row_violations(root_path, row))
    return violations


def _row_violations(root: Path, row: ScenarioRow) -> list[Violation]:
    if row.path.is_absolute() or ".." in row.path.parts:
        return [Violation(row.path, 1, 1, f"{row.scenario_id}: evidence path must be repository-relative")]
    source_path = root / row.path
    if not source_path.is_file():
        return [Violation(row.path, 1, 1, f"{row.scenario_id}: evidence file does not exist")]
    tree = ast.parse(source_path.read_text(encoding="utf-8"), filename=str(row.path))
    function = next(
        (
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == row.test_function
        ),
        None,
    )
    if function is None:
        return [Violation(row.path, 1, 1, f"{row.scenario_id}: evidence test function is missing")]
    test_ids = {
        node.args[0].value
        for node in ast.walk(function)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "get_by_test_id"
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, str)
    }
    violations = [
        Violation(
            row.path,
            function.lineno,
            function.col_offset + 1,
            f"{row.scenario_id}: stable selector {binding.selector} is missing",
        )
        for binding in row.selector_bindings
        if binding.selector not in test_ids
    ]
    source = ast.unparse(function)
    violations.extend(
        Violation(
            row.path,
            function.lineno,
            function.col_offset + 1,
            f"{row.scenario_id}: missing browser evidence source fragment {fragment}",
        )
        for fragment in row.browser_evidence_source_fragments
        if fragment not in source
    )
    violations.extend(
        Violation(
            row.path,
            function.lineno,
            function.col_offset + 1,
            f"{row.scenario_id}: missing outcome source fragment {fragment}",
        )
        for fragment in row.outcome_source_fragments
        if fragment not in source
    )
    violations.extend(_production_selector_violations(root, row))
    return violations


def _production_selector_violations(root: Path, row: ScenarioRow) -> list[Violation]:
    violations: list[Violation] = []
    seen: set[str] = set()
    for binding in row.selector_bindings:
        if binding.selector in seen:
            violations.append(
                Violation(row.path, 1, 1, f"{row.scenario_id}: duplicate stable selector {binding.selector}")
            )
        seen.add(binding.selector)
        if binding.production_source.is_absolute() or ".." in binding.production_source.parts:
            violations.append(
                Violation(
                    binding.production_source,
                    1,
                    1,
                    f"{row.scenario_id}: production source must be repository-relative",
                )
            )
            continue
        source_path = root / binding.production_source
        if not source_path.is_file():
            violations.append(
                Violation(binding.production_source, 1, 1, f"{row.scenario_id}: production source does not exist")
            )
            continue
        test_ids = _production_test_ids(source_path.read_text(encoding="utf-8"))
        if binding.selector not in test_ids:
            violations.append(
                Violation(
                    binding.production_source,
                    1,
                    1,
                    f"{row.scenario_id}: production source is missing data-testid {binding.selector}",
                )
            )
    return violations


def _production_test_ids(source: str) -> set[str]:
    object_maps = {
        match.group("name"): {
            literal.group("value") for literal in _OBJECT_MAP_LITERAL_PATTERN.finditer(match.group("body"))
        }
        for match in _OBJECT_MAP_PATTERN.finditer(source)
    }
    test_ids: set[str] = set()
    for attribute in _TEST_ID_ATTRIBUTE_PATTERN.finditer(source):
        if literal := attribute.group("literal") or attribute.group("braced_literal"):
            test_ids.add(literal)
        elif reference_name := attribute.group("reference_name"):
            test_ids.update(object_maps.get(reference_name, set()))
            test_ids.update(_attribute_literal_values(source, reference_name))
    return test_ids


def _attribute_literal_values(source: str, attribute_name: str) -> set[str]:
    # regex: justified - extracts the literal value assigned to a given JSX attribute name
    pattern = re.compile(
        rf"""\b{re.escape(attribute_name)}\s*=\s*(?:
            (?P<quote>["'])(?P<literal>[^"']+)(?P=quote)
            |\{{\s*(?P<braced_quote>["'])(?P<braced_literal>[^"']+)(?P=braced_quote)\s*\}}
        )""",
        re.VERBOSE,
    )
    return {
        literal
        for match in pattern.finditer(source)
        if (literal := match.group("literal") or match.group("braced_literal"))
    }
