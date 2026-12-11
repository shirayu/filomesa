#!/usr/bin/env python3
"""Check media-key construction and semantic type contracts.

This lint check prevents raw S3/storage path strings starting with "media/" from
being constructed directly and pins typed owner interfaces.
"""

import ast
import sys
from pathlib import Path

EXCLUDE_FILES = {
    "filomesa/domain/value_objects/media_constraints.py",
}

EXPECTED_FIELD_TYPES = {
    ("MediaObjectInfo", "key"): "MediaObjectKey",
    ("ImagePart", "variants"): "dict[str, MediaObjectKey]",
    ("InputAudioPart", "key"): "MediaObjectKey",
    ("OutputAudioPart", "key"): "MediaObjectKey",
    ("DocumentPart", "key"): "MediaObjectKey",
}

EXPECTED_BUILDER_RETURNS = {
    "pending": "MediaObjectKey",
    "pending_prefix": "MediaObjectPrefix",
    "message": "MediaObjectKey",
    "generated": "MediaObjectKey",
    "message_prefix": "MediaObjectPrefix",
    "generated_prefix": "MediaObjectPrefix",
    "user_prefix": "MediaObjectPrefix",
    "system_prefix": "MediaObjectPrefix",
}

EXPECTED_STORAGE_ARGUMENTS = {
    "put": {"key": "MediaObjectKey"},
    "list_objects": {"prefix": "MediaObjectPrefix | None"},
    "get": {"key": "MediaObjectKey"},
    "get_url": {"key": "MediaObjectKey"},
    "move": {"src_key": "MediaObjectKey", "dst_key": "MediaObjectKey"},
    "move_prefix": {"src_prefix": "MediaObjectPrefix", "dst_prefix": "MediaObjectPrefix"},
    "copy_prefix": {"src_prefix": "MediaObjectPrefix", "dst_prefix": "MediaObjectPrefix"},
    "delete": {"key": "MediaObjectKey"},
    "delete_prefix": {"prefix": "MediaObjectPrefix"},
}


def _repo_root() -> Path:
    path = Path(__file__).resolve()
    scripts_index = path.parts.index("scripts")
    return Path(*path.parts[:scripts_index])


class MediaKeyLiteralFinder(ast.NodeVisitor):
    def __init__(self, filename: str):
        self.filename = filename
        self.violations: list[tuple[int, str]] = []

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, str):
            val = node.value
            # Check for raw string literals starting with "media/" or "media/{"
            if val.startswith("media/") or val.startswith("media/{"):
                self.violations.append((node.lineno, val))

    def visit_JoinedStr(self, node: ast.JoinedStr) -> None:
        # Check f-strings. Typically, f"media/{user_id}..." has a constant prefix
        # at the start of node.values.
        if node.values:
            first_val = node.values[0]
            if isinstance(first_val, ast.Constant) and isinstance(first_val.value, str):
                val = first_val.value
                if val.startswith("media/") or val == "media/":
                    self.violations.append((node.lineno, f'f"{val}..."'))
        self.generic_visit(node)


class MediaKeySemanticTypeFinder(ast.NodeVisitor):
    """Check semantic types only in their canonical owner classes."""

    def __init__(self, filename: str):
        self.filename = filename
        self.class_name: str | None = None
        self.violations: list[tuple[int, str]] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        previous = self.class_name
        self.class_name = node.name
        self.generic_visit(node)
        self.class_name = previous

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if self.class_name is not None and isinstance(node.target, ast.Name):
            expected = EXPECTED_FIELD_TYPES.get((self.class_name, node.target.id))
            if expected is not None:
                self._check_annotation(node.lineno, node.annotation, expected, f"{self.class_name}.{node.target.id}")
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._check_function(node)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._check_function(node)
        self.generic_visit(node)

    def _check_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        if self.class_name == "MediaKeyBuilder" and node.name in EXPECTED_BUILDER_RETURNS:
            self._check_annotation(
                node.lineno,
                node.returns,
                EXPECTED_BUILDER_RETURNS[node.name],
                f"MediaKeyBuilder.{node.name} return",
            )
        if self.class_name == "MediaStorageInterface" and node.name in EXPECTED_STORAGE_ARGUMENTS:
            annotations = {
                argument.arg: argument.annotation
                for argument in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs)
            }
            for name, expected in EXPECTED_STORAGE_ARGUMENTS[node.name].items():
                self._check_annotation(
                    node.lineno,
                    annotations.get(name),
                    expected,
                    f"MediaStorageInterface.{node.name}({name})",
                )

    def _check_annotation(self, lineno: int, annotation: ast.expr | None, expected: str, owner: str) -> None:
        actual = ast.unparse(annotation) if annotation is not None else "<missing>"
        if actual != expected:
            self.violations.append((lineno, f"{owner} must use {expected}, found {actual}"))


def check_file(path: Path, *, check_literals: bool = True) -> list[str]:
    violations: list[str] = []
    try:
        content = path.read_text(encoding="utf-8")
        tree = ast.parse(content, filename=str(path))
        if check_literals:
            finder = MediaKeyLiteralFinder(str(path))
            finder.visit(tree)
            for lineno, val in finder.violations:
                violations.append(f"{path}:{lineno}: Raw media key literal found: {val}")
        semantic_finder = MediaKeySemanticTypeFinder(str(path))
        semantic_finder.visit(tree)
        for lineno, message in semantic_finder.violations:
            violations.append(f"{path}:{lineno}: {message}")
    except Exception as e:
        violations.append(f"{path}: Failed to parse: {e}")
    return violations


def run_check(backend_dir: Path | None = None, repo_root: Path | None = None) -> list[str]:
    resolved_repo_root = repo_root if repo_root is not None else _repo_root()
    resolved_backend_dir = backend_dir if backend_dir is not None else resolved_repo_root / "filomesa"
    errors: list[str] = []
    for path in resolved_backend_dir.glob("**/*.py"):
        rel_path = path.relative_to(resolved_repo_root)
        errors.extend(check_file(path, check_literals=str(rel_path) not in EXCLUDE_FILES))
    return errors


def main() -> int:
    repo_root = _repo_root()
    backend_dir = repo_root / "filomesa"

    errors = run_check(backend_dir, repo_root)

    if errors:
        print("✗ Media key contract violations found:")
        for error in errors:
            print(f"  {error}")
        return 1

    print("✓ Media keys use canonical builders and semantic owner types.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
