"""Classify changed paths for CI job gating.

Usage: git diff --name-only A B | python3 -I scripts/tools/github/ci_classify_changes.py

Reads changed paths (one per line) from stdin and prints two lines.

``code=false`` only when at least one path is given and every path is
documentation, landing-site, or GitHub community template content that no
backend, frontend, E2E, or container acceptance job consumes.

``landing=true`` when any path can affect the landing-site build; the inputs
mirror the ``paths`` filter of ``.github/workflows/landing-deploy.yml``.

Empty input sets both to true so a failed diff never skips checks.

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
LANDING_PREFIXES = ("landing/",)
LANDING_FILES = frozenset({"taskfiles/Taskfile.landing.yml", "package.json", "pnpm-lock.yaml"})


def _is_non_code(path: str) -> bool:
    return path in NON_CODE_FILES or path.startswith(NON_CODE_PREFIXES)


def has_code_changes(paths: Iterable[str]) -> bool:
    """Return True unless paths is non-empty and entirely non-code."""
    cleaned = [p for p in (line.strip() for line in paths) if p]
    return not cleaned or not all(_is_non_code(p) for p in cleaned)


def has_landing_changes(paths: Iterable[str]) -> bool:
    """Return True when paths is empty or any path can affect the landing build."""
    cleaned = [p for p in (line.strip() for line in paths) if p]
    return not cleaned or any(p in LANDING_FILES or p.startswith(LANDING_PREFIXES) for p in cleaned)


def main() -> int:
    paths = sys.stdin.read().splitlines()
    sys.stdout.write(f"code={'true' if has_code_changes(paths) else 'false'}\n")
    sys.stdout.write(f"landing={'true' if has_landing_changes(paths) else 'false'}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
