"""Classify changed paths for CI job gating.

Usage: git diff --name-only A B | python3 -I scripts/tools/github/ci_classify_changes.py

Reads changed paths (one per line) from stdin and prints ``code=true`` or
``code=false``. The result is ``code=false`` only when at least one path is
given and every path is documentation, landing-site, or GitHub community
template content that no backend, frontend, E2E, or container acceptance job
consumes. Empty input is treated as code so a failed diff never skips tests.

Standard library only: the CI ``changes`` job runs it on the bare runner
interpreter before any toolchain is installed.
"""

import sys
from collections.abc import Iterable

NON_CODE_PREFIXES = (
    "docs/",
    "landing/",
    ".github/ISSUE_TEMPLATE/",
    ".github/PULL_REQUEST_TEMPLATE/",
)
NON_CODE_FILES = frozenset({".github/FUNDING.yml"})


def _is_non_code(path: str) -> bool:
    return path in NON_CODE_FILES or path.startswith(NON_CODE_PREFIXES)


def has_code_changes(paths: Iterable[str]) -> bool:
    """Return True unless paths is non-empty and entirely non-code."""
    cleaned = [p for p in (line.strip() for line in paths) if p]
    return not cleaned or not all(_is_non_code(p) for p in cleaned)


def main() -> int:
    sys.stdout.write(f"code={'true' if has_code_changes(sys.stdin) else 'false'}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
