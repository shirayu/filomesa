from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, cast


def _repo_root() -> Path:
    path = Path(__file__).resolve()
    scripts_index = path.parts.index("scripts")
    return Path(*path.parts[:scripts_index])


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _load_package_manager(package_json_path: Path) -> str:
    data = json.loads(_read_text(package_json_path))
    package_manager = data.get("packageManager")
    if not package_manager:
        raise ValueError("package.json is missing packageManager")
    return str(package_manager)


def _tomllib_loads(text: str) -> dict[str, Any]:
    try:
        import tomllib

        return tomllib.loads(text)
    except ModuleNotFoundError:  # pragma: no cover - py<3.11 fallback
        import tomli  # pyright: ignore[reportMissingModuleSource]  # tomli has no stubs

        return tomli.loads(text)  # pyright: ignore[reportUnknownMemberType,reportUnknownVariableType]  # tomli has no stubs


def _load_mise_lock_pnpm_version(mise_lock_path: Path) -> str:
    data = _tomllib_loads(_read_text(mise_lock_path))
    tools: Any = data.get("tools") or {}
    pnpm_entries: Any = tools.get("pnpm")
    if not pnpm_entries:
        raise ValueError("mise.lock is missing tools.pnpm")
    # mise.lock stores each tool as a list of entries; take the first one
    entry: Any = cast(Any, pnpm_entries[0] if isinstance(pnpm_entries, list) else pnpm_entries)
    version: Any = entry.get("version")
    if not version:
        raise ValueError("mise.lock tools.pnpm entry is missing version")
    return str(version)


def run_check(package_json_path: Path, mise_lock_path: Path) -> str | None:
    package_manager = _load_package_manager(package_json_path)
    pnpm_version = _load_mise_lock_pnpm_version(mise_lock_path)

    expected = f"pnpm@{pnpm_version}"
    if package_manager != expected:
        return (
            "packageManager mismatch: "
            f"package.json has {package_manager!r}, "
            f"mise.lock has pnpm {pnpm_version!r}. "
            f"Expected {expected!r}."
        )
    return None


def main() -> int:
    repo_root = _repo_root()
    package_json_path = repo_root / "package.json"
    mise_lock_path = repo_root / "mise.lock"

    issue = run_check(package_json_path, mise_lock_path)
    if issue is not None:
        print(issue, file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
