#!/usr/bin/env python3
"""Check URL domains and email domains in tests, config files, and docs."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

CHECKED_CONFIG_FILENAMES = frozenset({"pyproject.toml", "package.json"})


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Lint URLs and email domains against allowed lists.")
    parser.add_argument(
        "--config",
        type=Path,
        required=True,
        help="Path to the url-domains.json configuration file.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        required=True,
        help="Repository root directory.",
    )
    parser.add_argument(
        "--documentation-root",
        type=Path,
        action="append",
        default=[],
        help="Documentation directory to scan for Markdown files. Can be passed multiple times.",
    )
    return parser.parse_args()


def load_config(config_path: Path) -> dict[str, Any]:
    if not config_path.exists():
        print(f"❌ Configuration file not found at {config_path}", file=sys.stderr)
        sys.exit(1)
    with config_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def should_check_file(path: Path, root: Path, documentation_roots: tuple[Path, ...] = ()) -> bool:
    # Get path relative to the repository root
    try:
        rel_path = path.relative_to(root)
    except ValueError:
        rel_path = path

    # Exclude standard directories
    parts = rel_path.parts
    excluded_dirs = {
        ".git",
        ".venv",
        ".venv-container",
        "node_modules",
        "tmp",
        "dist",
        ".task",
        ".complexipy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "coverage",
        "__pycache__",
    }
    if any(p in excluded_dirs for p in parts):
        return False

    # Check match patterns
    # Test code
    if len(parts) > 0 and parts[0] == "tests" and path.suffix == ".py":
        return True
    if (
        len(parts) >= 3
        and parts[0] == "frontend"
        and parts[1] == "src"
        and (path.name.endswith(".test.ts") or path.name.endswith(".test.tsx"))
    ):
        return True
    # Configuration files
    if path.name.startswith(".env") or path.name in CHECKED_CONFIG_FILENAMES:
        return True
    # Documentation
    if path.suffix == ".md" and any(path.is_relative_to(doc_root) for doc_root in documentation_roots):
        return True
    if len(parts) == 1 and parts[0] == "README.md":
        return True

    return False


def check_domain(domain: str, config: dict[str, Any]) -> tuple[bool, str | None]:
    domain = domain.lower()

    # 0. Single-label hostnames (e.g. db, testserver, llama-swap) are allowed
    if "." not in domain:
        return True, None

    # 1. Allowed external domains (exact match)
    if domain in config.get("allowed_external_domains", []):
        return True, None

    # 2. Allowed domains (exact or subdomain)
    for allowed in config.get("allowed_domains", []):
        if domain == allowed or domain.endswith("." + allowed):
            return True, None

    # 3. Allowed TLDs (exact match on the TLD part)
    parts = domain.split(".")
    tld = parts[-1]
    if tld in config.get("allowed_tlds", []):
        return True, None

    # 4. Blocked domains (exact or subdomain)
    for blocked in config.get("blocked_domains", []):
        if domain == blocked or domain.endswith("." + blocked):
            return False, f"Domain '{domain}' is blocked by configuration (matches blocked domain '{blocked}')."

    # 5. Blocked TLDs (exact match on the TLD part)
    if tld in config.get("blocked_tlds", []):
        return False, f"Domain '{domain}' is blocked by configuration (uses blocked TLD '.{tld}')."

    # 6. Unknown domain
    return False, f"Domain '{domain}' is not recognized. Please add it to 'url-domains.json' or use a compliant domain."


def normalize_matched_domain(domain: str) -> str:
    domain = domain.rstrip(".,;:)'\"")
    if ":" in domain:
        return domain.split(":")[0]
    return domain


def check_line_domains(
    line: str,
    config: dict[str, Any],
    url_pattern: re.Pattern[str],
    email_pattern: re.Pattern[str],
) -> list[str]:
    if "lint: url-allow" in line:
        return []

    issues: list[str] = []
    for url_match in url_pattern.finditer(line):
        domain = normalize_matched_domain(url_match.group(1))
        is_allowed, reason = check_domain(domain, config)
        if not is_allowed and reason is not None:
            issues.append(reason)

    for email_match in email_pattern.finditer(line):
        domain = normalize_matched_domain(email_match.group(1))
        is_allowed, reason = check_domain(domain, config)
        if not is_allowed and reason is not None:
            issues.append(reason)

    return issues


def run_check(root: Path, documentation_roots: tuple[Path, ...], config: dict[str, Any]) -> tuple[list[str], int]:
    # regex: justified - extracts the host from an http(s) URL found in repository text
    url_pattern = re.compile(r"https?://([a-zA-Z0-9.\-_]+)")
    # regex: justified - extracts the domain from an email address found in repository text
    email_pattern = re.compile(r"[a-zA-Z0-9.\-_+]+@([a-zA-Z0-9.\-_]+\.[a-zA-Z]{2,})")

    issues: list[str] = []
    checked_files_count = 0

    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if not should_check_file(path, root, documentation_roots):
            continue

        checked_files_count += 1
        rel_path_str = path.relative_to(root).as_posix()

        try:
            content = path.read_text(encoding="utf-8")
        except Exception:
            # Skip binary files or unreadable files silently
            continue

        lines = content.splitlines()
        for line_idx, line in enumerate(lines, 1):
            for reason in check_line_domains(line, config, url_pattern, email_pattern):
                issues.append(f"❌ {rel_path_str}:{line_idx}: {reason}")

    return issues, checked_files_count


def main() -> int:
    args = parse_args()
    config = load_config(args.config)
    root = args.root.resolve()
    documentation_roots = tuple(path.resolve() for path in args.documentation_root)

    issues, checked_files_count = run_check(root, documentation_roots, config)

    if issues:
        for issue in issues:
            print(issue, file=sys.stderr)
        print("\nFound URL/email domain errors in checked files.", file=sys.stderr)
        return 1

    print(f"✓ URL domain checks passed. Checked {checked_files_count} files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
