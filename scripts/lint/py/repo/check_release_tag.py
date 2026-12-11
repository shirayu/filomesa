from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.app_release_version import AppReleaseVersion


def _repo_root() -> Path:
    path = Path(__file__).resolve()
    scripts_index = path.parts.index("scripts")
    return Path(*path.parts[:scripts_index])


def _parse(label: str, value: str) -> str | None:
    try:
        AppReleaseVersion.parse(value)
    except AppException:
        return f"{label} {value!r} is not a canonical YYYY.M.D.N release version (no 'v' prefix, no zero padding)."
    return None


def run_check(pyproject_path: Path, tag: str | None) -> str | None:
    project = tomllib.loads(pyproject_path.read_text(encoding="utf-8")).get("project", {})
    version = project.get("version")
    if not isinstance(version, str) or not version:
        return "pyproject.toml is missing project.version"

    issue = _parse("pyproject.toml project.version", version)
    if issue is not None:
        return issue
    if tag is None:
        return None

    issue = _parse("release tag", tag)
    if issue is not None:
        return issue
    if tag != version:
        return f"release tag {tag!r} does not match pyproject.toml project.version {version!r}."
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default=None, help="Release tag to compare with project.version")
    args = parser.parse_args()

    issue = run_check(_repo_root() / "pyproject.toml", args.tag)
    if issue is not None:
        print(issue, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
