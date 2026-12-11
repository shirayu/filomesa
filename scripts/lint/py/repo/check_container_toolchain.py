"""Ensure production image tool versions match the resolved mise toolchain."""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path
from typing import Any, cast

MISE_LOCK_PATH = Path("mise.lock")
PRODUCTION_DOCKERFILE_PATH = Path("containers/prod/Dockerfile")

_IMAGE_PREFIXES = {
    "python": "python:",
    "node": "node:",
    "uv": "ghcr.io/astral-sh/uv:",
}


def _repo_root() -> Path:
    path = Path(__file__).resolve()
    scripts_index = path.parts.index("scripts")
    return Path(*path.parts[:scripts_index])


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _load_mise_versions(mise_lock_path: Path) -> dict[str, str]:
    data = tomllib.loads(_read_text(mise_lock_path))
    tools: Any = data.get("tools") or {}
    versions: dict[str, str] = {}
    for tool_name in _IMAGE_PREFIXES:
        entries: Any = tools.get(tool_name)
        if not entries:
            raise ValueError(f"mise.lock is missing tools.{tool_name}")
        entry = cast(Any, entries[0] if isinstance(entries, list) else entries)
        version = entry.get("version")
        if not version:
            raise ValueError(f"mise.lock tools.{tool_name} entry is missing version")
        versions[tool_name] = str(version)
    return versions


def _version_from_from_line(line: str, tool_name: str) -> str | None:
    if not line.startswith("FROM "):
        return None
    image_reference = line[5:].split(maxsplit=1)[0]
    prefix = _IMAGE_PREFIXES[tool_name]
    if not image_reference.startswith(prefix):
        return None
    tag = image_reference[len(prefix) :]
    suffixes = {
        "python": ("-slim-trixie", "-trixie"),
        "node": ("-trixie-slim",),
        "uv": ("",),
    }
    for suffix in suffixes[tool_name]:
        if suffix == "" or tag.endswith(suffix):
            return tag[: -len(suffix)] if suffix else tag
    return None


def _load_docker_versions(dockerfile_path: Path) -> dict[str, tuple[str, ...]]:
    versions: dict[str, list[str]] = {tool_name: [] for tool_name in _IMAGE_PREFIXES}
    for line in _read_text(dockerfile_path).splitlines():
        stripped = line.strip()
        for tool_name in _IMAGE_PREFIXES:
            version = _version_from_from_line(stripped, tool_name)
            if version:
                versions[tool_name].append(version)
    return {tool_name: tuple(values) for tool_name, values in versions.items()}


def run_check(
    mise_lock_path: Path = MISE_LOCK_PATH,
    dockerfile_path: Path = PRODUCTION_DOCKERFILE_PATH,
) -> list[str]:
    """Return independent contract violations without performing I/O side effects."""
    try:
        expected = _load_mise_versions(mise_lock_path)
    except (OSError, ValueError) as error:
        return [str(error)]

    actual = _load_docker_versions(dockerfile_path)
    issues: list[str] = []
    for tool_name, expected_version in expected.items():
        actual_versions = actual[tool_name]
        if not actual_versions:
            issues.append(f"production Dockerfile has no {tool_name} base image")
            continue
        mismatches = sorted(set(actual_versions) - {expected_version})
        if mismatches:
            issues.append(
                f"production Dockerfile {tool_name} versions {mismatches!r} do not match "
                f"mise.lock version {expected_version!r}"
            )
    return issues


def main() -> int:
    repo_root = _repo_root()
    issues = run_check(
        mise_lock_path=repo_root / MISE_LOCK_PATH,
        dockerfile_path=repo_root / PRODUCTION_DOCKERFILE_PATH,
    )
    if issues:
        for issue in issues:
            print(issue, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
