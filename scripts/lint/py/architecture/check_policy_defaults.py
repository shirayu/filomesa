"""Check policy-looking defaults are sourced from owned constants or settings."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path
from typing import cast

from pydantic import BaseModel, ConfigDict

from filomesa.infrastructure.console import rich_console

DEFAULT_POLICY_PATH = Path("config/policy/policy-defaults.json")
DEFAULT_ROOT = Path(".")
GENERATED_MARKERS = (".gen.", "_generated", "/generated/")


class Policy(BaseModel):
    model_config = ConfigDict(frozen=True)

    blocking_scopes: tuple[str, ...]
    source_of_truth_scopes: tuple[str, ...]
    policy_name_matchers: tuple[str, ...]
    allowed_literals: frozenset[int | float]
    exemption: str


class Issue(BaseModel):
    model_config = ConfigDict(frozen=True)

    path: Path
    line: int
    column: int
    message: str

    def render(self) -> str:
        return f"{self.path}:{self.line}:{self.column} {self.message}"


def load_policy(path: Path) -> Policy:
    data = cast(dict[str, object], json.loads(path.read_text(encoding="utf-8")))
    return Policy(
        blocking_scopes=tuple(_as_str_list(data, "blocking_scopes")),
        source_of_truth_scopes=tuple(_as_str_list(data, "source_of_truth_scopes")),
        policy_name_matchers=tuple(matcher.lower() for matcher in _as_str_list(data, "policy_name_matchers")),
        allowed_literals=frozenset(_as_number_list(data, "allowed_literals")),
        exemption=str(data["exemption"]),
    )


def _as_str_list(data: dict[str, object], key: str) -> list[str]:
    value = data.get(key)
    if not isinstance(value, list):
        raise ValueError(f"{key} must be a list of strings")
    items = cast(list[object], value)
    if not all(isinstance(item, str) for item in items):
        raise ValueError(f"{key} must be a list of strings")
    return cast(list[str], items)


def _as_number_list(data: dict[str, object], key: str) -> list[int | float]:
    value = data.get(key)
    if not isinstance(value, list):
        raise ValueError(f"{key} must be a list of numbers")
    items = cast(list[object], value)
    if not all(_is_plain_number(item) for item in items):
        raise ValueError(f"{key} must be a list of numbers")
    return cast(list[int | float], items)


def _is_plain_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _normalize_rel(path: Path) -> str:
    return path.as_posix()


def _is_under(rel_path: str, scope: str) -> bool:
    normalized = scope.rstrip("/")
    return rel_path == normalized or rel_path.startswith(f"{normalized}/")


def _is_in_scopes(rel_path: str, scopes: tuple[str, ...]) -> bool:
    return any(_is_under(rel_path, scope) for scope in scopes)


def _is_generated(rel_path: str) -> bool:
    return any(marker in rel_path for marker in GENERATED_MARKERS)


def _iter_python_files(root: Path, policy: Policy) -> list[Path]:
    files: set[Path] = set()
    for scope in policy.blocking_scopes:
        target = root / scope
        if target.is_file() and target.suffix == ".py":
            files.add(target)
        elif target.is_dir():
            files.update(path for path in target.rglob("*.py") if not any(part.startswith(".") for part in path.parts))
    return sorted(files)


def _has_reasoned_exemption(source_lines: list[str], lineno: int, marker: str) -> bool:
    line = source_lines[lineno - 1] if 0 < lineno <= len(source_lines) else ""
    marker_index = line.find(marker)
    if marker_index < 0:
        return False
    return bool(line[marker_index + len(marker) :].strip())


def _reasonless_exemption_lines(source_lines: list[str], marker: str) -> list[int]:
    lines: list[int] = []
    for index, line in enumerate(source_lines, start=1):
        marker_index = line.find(marker)
        if marker_index >= 0 and not line[marker_index + len(marker) :].strip():
            lines.append(index)
    return lines


def _numeric_literal(node: ast.AST, allowed_literals: frozenset[int | float]) -> int | float | None:
    if not isinstance(node, ast.Constant) or not _is_plain_number(node.value):
        return None
    value = cast(int | float, node.value)
    if value in allowed_literals:
        return None
    return value


def _is_policy_name(name: str, matchers: tuple[str, ...]) -> bool:
    normalized = name.lower()
    return any(matcher in normalized for matcher in matchers)


def _target_name(target: ast.expr) -> str | None:
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    return None


def _call_name(call: ast.Call) -> str | None:
    func = call.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


class _PolicyDefaultVisitor(ast.NodeVisitor):
    def __init__(self, path: Path, source_lines: list[str], policy: Policy) -> None:
        self._path = path
        self._source_lines = source_lines
        self._policy = policy
        self._function_depth = 0
        self.issues: list[Issue] = []

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:  # noqa: N802
        self._check_arguments(node.args)
        self._function_depth += 1
        self.generic_visit(node)
        self._function_depth -= 1

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:  # noqa: N802
        self._check_arguments(node.args)
        self._function_depth += 1
        self.generic_visit(node)
        self._function_depth -= 1

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:  # noqa: N802
        if self._function_depth > 0 or node.value is None:
            self.generic_visit(node)
            return
        name = _target_name(node.target)
        if name is None or not _is_policy_name(name, self._policy.policy_name_matchers):
            self.generic_visit(node)
            return
        self._check_policy_value(name, node.value, node)
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:  # noqa: N802
        if self._function_depth > 0:
            self.generic_visit(node)
            return
        for target in node.targets:
            name = _target_name(target)
            if name is not None and _is_policy_name(name, self._policy.policy_name_matchers):
                self._check_policy_value(name, node.value, node)
        self.generic_visit(node)

    def _check_arguments(self, arguments: ast.arguments) -> None:
        positional_args = [*arguments.posonlyargs, *arguments.args]
        positional_defaults = [None] * (len(positional_args) - len(arguments.defaults)) + list(arguments.defaults)
        for arg, default in zip(positional_args, positional_defaults, strict=True):
            if default is not None:
                self._check_parameter_default(arg.arg, default)
        for arg, default in zip(arguments.kwonlyargs, arguments.kw_defaults, strict=True):
            if default is not None:
                self._check_parameter_default(arg.arg, default)

    def _check_parameter_default(self, name: str, value: ast.expr) -> None:
        if not _is_policy_name(name, self._policy.policy_name_matchers):
            return
        self._check_policy_value(name, value, value)

    def _check_policy_value(self, name: str, value: ast.AST, report_node: ast.AST) -> None:
        if isinstance(value, ast.Call) and _call_name(value) == "Field":
            for keyword in value.keywords:
                if keyword.arg in {"default", "default_factory"}:
                    self._check_literal(name, keyword.value, keyword.value)
            return
        self._check_literal(name, value, report_node)

    def _check_literal(self, name: str, value_node: ast.AST, report_node: ast.AST) -> None:
        literal = _numeric_literal(value_node, self._policy.allowed_literals)
        if literal is None:
            return
        line = getattr(report_node, "lineno", 1)
        if _has_reasoned_exemption(self._source_lines, line, self._policy.exemption):
            return
        self.issues.append(
            Issue(
                path=self._path,
                line=line,
                column=getattr(report_node, "col_offset", 0),
                message=(
                    "POLICYDEFAULT001: policy-looking default "
                    f"`{name}` uses numeric literal `{literal}`; move the value to an owned constant/settings "
                    f"source or add `{self._policy.exemption} <reason>`."
                ),
            )
        )


def check_file(path: Path, *, root: Path = DEFAULT_ROOT, policy: Policy | None = None) -> list[Issue]:
    active_policy = policy or load_policy(root / DEFAULT_POLICY_PATH)
    rel_path = _normalize_rel(path.relative_to(root) if path.is_absolute() else path)
    if _is_generated(rel_path) or not _is_in_scopes(rel_path, active_policy.blocking_scopes):
        return []
    if _is_in_scopes(rel_path, active_policy.source_of_truth_scopes):
        return []
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=rel_path)
    except (OSError, SyntaxError, UnicodeDecodeError) as exc:
        return [
            Issue(
                path=Path(rel_path),
                line=1,
                column=0,
                message=f"POLICYDEFAULT001: failed to inspect file: {exc}",
            )
        ]

    source_lines = source.splitlines()
    issues = [
        Issue(
            path=Path(rel_path),
            line=line,
            column=0,
            message=f"POLICYDEFAULT002: `{active_policy.exemption}` requires a non-empty reason.",
        )
        for line in _reasonless_exemption_lines(source_lines, active_policy.exemption)
    ]
    visitor = _PolicyDefaultVisitor(Path(rel_path), source_lines, active_policy)
    visitor.visit(tree)
    issues.extend(visitor.issues)
    return issues


def run_check(root: Path = DEFAULT_ROOT, policy_path: Path = DEFAULT_POLICY_PATH) -> list[Issue]:
    resolved_root = root.resolve()
    policy = load_policy(policy_path if policy_path.is_absolute() else resolved_root / policy_path)
    issues: list[Issue] = []
    for path in _iter_python_files(resolved_root, policy):
        rel_path = _normalize_rel(path.relative_to(resolved_root))
        if _is_generated(rel_path) or _is_in_scopes(rel_path, policy.source_of_truth_scopes):
            continue
        issues.extend(check_file(path, root=resolved_root, policy=policy))
    return sorted(issues, key=lambda issue: (str(issue.path), issue.line, issue.column, issue.message))


def main() -> int:
    parser = argparse.ArgumentParser(description="Check policy defaults are not hardcoded in boundary layers.")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--policy-path", type=Path, default=DEFAULT_POLICY_PATH)
    args = parser.parse_args()

    issues = run_check(args.root, args.policy_path)
    if issues:
        for issue in issues:
            rich_console.print_error(issue.render())
        return 1
    rich_console.print_success("Policy defaults check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
