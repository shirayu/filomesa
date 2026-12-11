#!/usr/bin/env python3
"""Check that vite.config.ts proxy entries cover all backend API prefixes.

The source of truth for backend path prefixes is:
  - filomesa/presentation/constants.py  (APIPrefix enum values)
  - filomesa/infrastructure/config/routing_config.py  (api_prefixes property,
    which may add extra literal prefixes such as "/health")

Every prefix must appear as a proxy key in vite.config.ts so the Vite dev
server forwards requests to the backend instead of falling through to the SPA.
"""

import re
import sys
from pathlib import Path


def _repo_root() -> Path:
    path = Path(__file__).resolve()
    scripts_index = path.parts.index("scripts")
    return Path(*path.parts[:scripts_index])


def _extract_vite_proxy_keys(vite_config: Path) -> set[str]:
    """Return path prefixes declared in the proxy block of vite.config.ts."""
    text = vite_config.read_text(encoding="utf-8")
    # regex: justified - extracts the `proxy: { ... }` block body from vite.config.ts source text
    proxy_match = re.search(r"proxy:\s*\{(.+?)\n\s{4}\}", text, re.DOTALL)
    if not proxy_match:
        return set()
    # regex: justified - extracts each quoted proxy key (`"/prefix":`) from the proxy block body
    return set(re.findall(r'"(/[^"]+)"\s*:', proxy_match.group(1)))


def _extract_api_prefix_values(constants_file: Path) -> list[str]:
    """Return string values from the APIPrefix StrEnum."""
    text = constants_file.read_text(encoding="utf-8")
    # Match the APIPrefix class body up to the next class definition
    # regex: justified - extracts the APIPrefix StrEnum class body up to the next top-level class
    match = re.search(r"class APIPrefix\(StrEnum\):.*?\n(.*?)(?=\nclass |\Z)", text, re.DOTALL)
    if not match:
        print(f"ERROR: could not find APIPrefix in {constants_file}")
        sys.exit(1)
    # regex: justified - extracts each string literal value (`= "/prefix"`) assigned to an APIPrefix member
    return re.findall(r'=\s*"(/[^"]+)"', match.group(1))


def _extract_routing_config_literals(routing_config: Path) -> list[str]:
    """Return extra literal prefixes added directly in api_prefixes property."""
    text = routing_config.read_text(encoding="utf-8")
    # regex: justified - extracts the return-tuple expression body of the api_prefixes property
    match = re.search(r"def api_prefixes.*?return\s*\(([^)]+)\)", text, re.DOTALL)
    if not match:
        return []
    # Only capture quoted string literals (not self.xxx variable references)
    # regex: justified - extracts quoted string literal prefixes, skipping self.xxx variable references
    return re.findall(r'["\'](/[^"\']+)["\']', match.group(1))


def run_check(vite_config: Path, constants_file: Path, routing_config: Path) -> tuple[list[str], list[str]]:
    proxy_keys = _extract_vite_proxy_keys(vite_config)
    api_prefixes = _extract_api_prefix_values(constants_file)
    extra_literals = _extract_routing_config_literals(routing_config)

    required = sorted(set(api_prefixes) | set(extra_literals))
    missing = [p for p in required if p not in proxy_keys]
    return missing, required


def main() -> int:
    repo_root = _repo_root()
    vite_config = repo_root / "vite.config.ts"
    constants_file = repo_root / "filomesa" / "presentation" / "constants.py"
    routing_config = repo_root / "filomesa" / "infrastructure" / "config" / "routing_config.py"

    for path in (vite_config, constants_file, routing_config):
        if not path.exists():
            print(f"ERROR: {path} not found")
            return 1

    missing, required = run_check(vite_config, constants_file, routing_config)

    if missing:
        print("✗ vite.config.ts proxy is missing entries for backend API prefixes:")
        for prefix in missing:
            print(f"  - {prefix}")
        print()
        print("Add the missing prefixes to the proxy block in vite.config.ts, e.g.:")
        for prefix in missing:
            print(
                f'      "{prefix}": '
                "{ target: process.env.VITE_FILOMESA_API_URL!, changeOrigin: true, secure: false },"
            )
        return 1

    print(f"✓ vite.config.ts proxy covers all {len(required)} backend API prefixes: {required}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
