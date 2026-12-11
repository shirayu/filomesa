"""Enforce the check-/checker/lint naming split for custom lint scripts.

`lint` names the tool family (top-level `scripts/lint/`, shared infra like
`scripts/lib/lint-runner.ts`). `check-`/`check_` prefixes every public
entrypoint that Taskfile, `run-ts-lints.ts`, or a guide toml's `source` field
invokes directly. `checker`/`_checker` names internal implementation, and a
checker implementation large enough to need its own subpackage belongs under
`scripts/packages/`, not directly under `scripts/lint/{py,ts}/<group>/`.
`linter` is not used anywhere in this codebase and must not be introduced.
See `docs/cross-cutting/lint-strategy/README.md`.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from filomesa.infrastructure.console import rich_console

PY_ROOT = Path("scripts/lint/py")
TS_ROOT = Path("scripts/lint/ts")
EXCLUDED_DIR_NAMES = {"__pycache__"}
CHECKER_DIR_SUFFIXES = ("_checker", "-checker")


def _group_dirs(root: Path) -> list[Path]:
    if not root.exists():
        return []
    return sorted(p for p in root.iterdir() if p.is_dir() and p.name not in EXCLUDED_DIR_NAMES)


def _linter_violations(root: Path) -> list[str]:
    issues: list[str] = []
    for path in sorted(root.rglob("*")):
        if "__pycache__" in path.parts:
            continue
        if "linter" in path.name.lower():
            issues.append(f"{path}: name must not contain 'linter'; use 'lint' (mechanism) or 'check'/'checker'")
    return issues


def _checker_placement_violations(root: Path) -> list[str]:
    issues: list[str] = []
    for group_dir in _group_dirs(root):
        for path in sorted(group_dir.iterdir()):
            name = path.name.lower()
            if path.is_dir() and (name == "checker" or name.endswith(CHECKER_DIR_SUFFIXES)):
                issues.append(
                    f"{path}: a checker implementation package does not belong directly under "
                    f"{root}/<group>/; move the implementation to scripts/packages/ and keep a thin "
                    "check-/check_ entrypoint here"
                )
    return issues


def run_check(py_root: Path = PY_ROOT, ts_root: Path = TS_ROOT) -> list[str]:
    issues: list[str] = []
    issues.extend(_linter_violations(py_root))
    issues.extend(_linter_violations(ts_root))
    issues.extend(_checker_placement_violations(py_root))
    issues.extend(_checker_placement_violations(ts_root))
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description="Check custom lint script naming conventions.")
    parser.add_argument("--py-root", type=Path, default=PY_ROOT)
    parser.add_argument("--ts-root", type=Path, default=TS_ROOT)
    args = parser.parse_args()
    issues = run_check(args.py_root, args.ts_root)
    if issues:
        for issue in issues:
            rich_console.print_error(issue)
        return 1
    rich_console.print_success("Lint script naming OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
