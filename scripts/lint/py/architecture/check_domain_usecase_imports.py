#!/usr/bin/env python3
"""Enforce the approved third-party imports in domain and use-case code."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from scripts.packages.architecture_checker.third_party_import_policy import (
    ImportPolicyIssue,
    check_domain_usecase_imports,
)


def run_check(backend_path: Path = Path("filomesa")) -> list[ImportPolicyIssue]:
    """Return violations of the approved third-party imports policy."""
    return check_domain_usecase_imports(backend_path.resolve())


def main() -> int:
    """Run the import policy check and report actionable violations."""
    parser = argparse.ArgumentParser()
    parser.add_argument("backend_path", type=Path, nargs="?", default=Path("filomesa"))
    args = parser.parse_args()
    issues = run_check(args.backend_path)
    for issue in issues:
        print(f"{issue.path}:{issue.line}: {issue.detail}")
    return int(bool(issues))


if __name__ == "__main__":
    sys.exit(main())
