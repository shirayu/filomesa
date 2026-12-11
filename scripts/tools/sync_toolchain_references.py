from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

_IMAGE_PREFIXES = {
    "python": ("python:", ("-slim-trixie", "-trixie")),
    "node": ("node:", ("-trixie-slim",)),
    "uv": ("ghcr.io/astral-sh/uv:", ("",)),
}


def _load_pnpm_version(mise_lock_path: Path) -> str:
    import tomllib

    data = tomllib.loads(mise_lock_path.read_text(encoding="utf-8"))
    tools: Any = data.get("tools") or {}
    pnpm_entries: Any = tools.get("pnpm")
    if not pnpm_entries:
        raise ValueError(f"{mise_lock_path} is missing tools.pnpm")
    entry: Any = cast(Any, pnpm_entries[0] if isinstance(pnpm_entries, list) else pnpm_entries)
    version: Any = entry.get("version")
    if not version:
        raise ValueError(f"{mise_lock_path} tools.pnpm entry is missing version")
    return str(version)


def _load_mise_versions(mise_lock_path: Path) -> dict[str, str]:
    import tomllib

    data = tomllib.loads(mise_lock_path.read_text(encoding="utf-8"))
    tools: Any = data.get("tools") or {}
    versions: dict[str, str] = {}
    for tool_name in _IMAGE_PREFIXES:
        entries: Any = tools.get(tool_name)
        if not entries:
            raise ValueError(f"{mise_lock_path} is missing tools.{tool_name}")
        entry: Any = cast(Any, entries[0] if isinstance(entries, list) else entries)
        version: Any = entry.get("version")
        if not version:
            raise ValueError(f"{mise_lock_path} tools.{tool_name} entry is missing version")
        versions[tool_name] = str(version)
    return versions


def _image_suffix(tool_name: str, tag: str) -> str | None:
    _, suffixes = _IMAGE_PREFIXES[tool_name]
    for suffix in suffixes:
        if suffix == "" or tag.endswith(suffix):
            return suffix
    return None


def _split_from_instruction(line: str) -> tuple[str, str, str] | None:
    image_start = 0
    while image_start < len(line) and line[image_start].isspace():
        image_start += 1
    if line[image_start : image_start + 4] != "FROM":
        return None

    image_start += 4
    if image_start >= len(line) or not line[image_start].isspace():
        return None
    while image_start < len(line) and line[image_start].isspace():
        image_start += 1

    image_end = image_start
    while image_end < len(line) and not line[image_end].isspace():
        image_end += 1
    if image_start == image_end:
        return None
    return line[:image_start], line[image_start:image_end], line[image_end:]


def _json_object_member_values(source: str, target_key: str) -> list[tuple[int, int, object]]:
    decoder = json.JSONDecoder()
    cursor = 0
    while cursor < len(source) and source[cursor] in " \t\r\n":
        cursor += 1
    cursor += 1  # The caller has already validated that the document is a JSON object.
    matches: list[tuple[int, int, object]] = []

    while cursor < len(source):
        while cursor < len(source) and source[cursor] in " \t\r\n":
            cursor += 1
        if source[cursor] == "}":
            break

        key, key_end = decoder.raw_decode(source, cursor)
        cursor = key_end
        while cursor < len(source) and source[cursor] in " \t\r\n":
            cursor += 1
        cursor += 1  # Skip the member colon in the validated JSON object.
        while cursor < len(source) and source[cursor] in " \t\r\n":
            cursor += 1
        value_start = cursor
        value, value_end = decoder.raw_decode(source, value_start)
        if key == target_key:
            matches.append((value_start, value_end, value))

        cursor = value_end
        while cursor < len(source) and source[cursor] in " \t\r\n":
            cursor += 1
        if source[cursor] != ",":
            break
        cursor += 1
    return matches


def sync_container_toolchain(dockerfile_path: Path, mise_lock_path: Path) -> bool:
    expected_versions = _load_mise_versions(mise_lock_path)
    lines = dockerfile_path.read_text(encoding="utf-8").splitlines(keepends=True)
    seen = set[str]()
    updated_lines: list[str] = []

    for line in lines:
        from_instruction = _split_from_instruction(line)
        if from_instruction is None:
            updated_lines.append(line)
            continue

        line_prefix, image_reference, suffix_text = from_instruction
        updated_reference = image_reference
        for tool_name, (image_prefix, _) in _IMAGE_PREFIXES.items():
            if not image_reference.startswith(image_prefix):
                continue
            tag = image_reference[len(image_prefix) :]
            suffix = _image_suffix(tool_name, tag)
            if suffix is None:
                raise ValueError(f"Unsupported {tool_name} image tag {tag!r} in {dockerfile_path}")
            seen.add(tool_name)
            updated_reference = f"{image_prefix}{expected_versions[tool_name]}{suffix}"
            break

        if updated_reference != image_reference:
            updated_lines.append(f"{line_prefix}{updated_reference}{suffix_text}")
        else:
            updated_lines.append(line)

    missing = sorted(set(_IMAGE_PREFIXES) - seen)
    if missing:
        raise ValueError(f"{dockerfile_path} has no base image for: {', '.join(missing)}")
    updated_text = "".join(updated_lines)
    original_text = dockerfile_path.read_text(encoding="utf-8")
    if updated_text == original_text:
        return False
    dockerfile_path.write_text(updated_text, encoding="utf-8")
    return True


def sync_package_manager(package_json_path: Path, mise_lock_path: Path) -> bool:
    expected = f"pnpm@{_load_pnpm_version(mise_lock_path)}"
    package_text = package_json_path.read_text(encoding="utf-8")
    package_data = json.loads(package_text)
    if not package_data.get("packageManager"):
        raise ValueError(f"{package_json_path} is missing packageManager")
    if package_data["packageManager"] == expected:
        return False

    matches = _json_object_member_values(package_text, "packageManager")
    if len(matches) != 1:
        raise ValueError(f"Expected one packageManager field in {package_json_path}, found {len(matches)}")
    value_start, value_end, current = matches[0]
    if not isinstance(current, str):
        raise ValueError(f"Expected packageManager to be a string in {package_json_path}")
    updated_text = f"{package_text[:value_start]}{json.dumps(expected)}{package_text[value_end:]}"
    json.loads(updated_text)
    package_json_path.write_text(updated_text, encoding="utf-8")
    return True


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    package_json_path = repo_root / "package.json"
    mise_lock_path = repo_root / "mise.lock"
    dockerfile_path = repo_root / "containers/prod/Dockerfile"
    changed = sync_package_manager(package_json_path, mise_lock_path)
    if changed:
        print(f"Updated package.json packageManager to pnpm@{_load_pnpm_version(mise_lock_path)}")
    else:
        print("package.json packageManager already matches mise.lock")
    dockerfile_changed = sync_container_toolchain(dockerfile_path, mise_lock_path)
    if dockerfile_changed:
        print("Updated production Dockerfile tool images to match mise.lock")
    else:
        print("Production Dockerfile tool images already match mise.lock")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
