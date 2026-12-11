"""CLI entry point for workflow definition linting."""

from __future__ import annotations

import argparse
from collections.abc import Collection, Sequence
from typing import cast

from scripts.lint.py.contracts.check_workflow_definitions_core import (
    DEFAULT_EXCLUDED_DIRS,
    FORMAT_HUMAN,
    FORMAT_LINE,
    LintIssue,
    iter_files,
    print_issues,
    validate_file,
)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate workflow definition JSON files.")
    parser.add_argument(
        "--format",
        choices=[FORMAT_HUMAN, FORMAT_LINE],
        default=FORMAT_HUMAN,
        help="Output format: human or line.",
    )
    parser.add_argument(
        "--paths",
        nargs="+",
        required=True,
        help="Glob paths to workflow JSON files.",
    )
    parser.add_argument(
        "--exclude-dirs",
        nargs="*",
        default=list(DEFAULT_EXCLUDED_DIRS),
        help="Directory names to exclude from glob results.",
    )
    return parser.parse_args()


def run_check(paths: Sequence[str], excluded_dirs: Collection[str] = frozenset()) -> list[LintIssue]:
    files = iter_files(list(paths), excluded_dirs=set(excluded_dirs))
    issues: list[LintIssue] = []
    for file_path in files:
        issues.extend(validate_file(file_path))
    return issues


def main() -> int:
    try:
        args = _parse_args()
        paths = list(cast(Sequence[str], args.paths))
        exclude_dirs = set(cast(Sequence[str], args.exclude_dirs))
        output_format = cast(str, args.format)
        files = iter_files(paths, excluded_dirs=exclude_dirs)
        if not files:
            print("No workflow JSON files found.")
            return 0

        issues = run_check(paths, exclude_dirs)

        if issues:
            print_issues(issues, output_format)
            if any(issue.severity == "ERROR" for issue in issues):
                return 1
            return 0

        print(f"Workflow definition validation passed ({len(files)} files).")
        return 0
    except Exception as error:
        print(f"Workflow definition validation execution error: {error}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
