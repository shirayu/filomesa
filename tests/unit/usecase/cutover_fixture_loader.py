"""Load the closed cutover fixture part set from its manifest."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict


class _CutoverManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: int
    parts: list[str]


class _CutoverPart(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    rows: list[dict[str, object]]


def load_cutover_rows(manifest_path: Path) -> list[dict[str, object]]:
    """Load every cutover row after proving the manifest/file set is closed."""
    manifest_document = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest = _CutoverManifest.model_validate(manifest_document)
    fixture_root = manifest_path.parent.resolve()

    normalized_parts: list[str] = []
    for part_name in manifest.parts:
        part_path = Path(part_name)
        if part_path.is_absolute():
            raise ValueError(f"Cutover manifest part must be relative: {part_name}")
        if part_path.suffix != ".json":
            raise ValueError(f"Cutover manifest part must be JSON: {part_name}")
        resolved_part_path = (fixture_root / part_path).resolve()
        try:
            resolved_part_path.relative_to(fixture_root)
        except ValueError as exc:
            raise ValueError(f"Cutover manifest part escapes fixture root: {part_name}") from exc
        normalized_name = part_path.as_posix()
        if normalized_name in normalized_parts:
            raise ValueError(f"Cutover manifest contains duplicate part: {part_name}")
        normalized_parts.append(normalized_name)

    declared_parts = set(normalized_parts)
    actual_parts = {path.relative_to(fixture_root).as_posix() for path in fixture_root.glob("part-*.json")}
    missing_parts = sorted(declared_parts - actual_parts)
    undeclared_parts = sorted(actual_parts - declared_parts)
    if missing_parts or undeclared_parts:
        details: list[str] = []
        if missing_parts:
            details.append(f"missing part files: {', '.join(missing_parts)}")
        if undeclared_parts:
            details.append(f"undeclared part files: {', '.join(undeclared_parts)}")
        raise ValueError("Cutover manifest closure mismatch (" + "; ".join(details) + ")")

    rows: list[dict[str, object]] = []
    for part_name in normalized_parts:
        part = _CutoverPart.model_validate(json.loads((fixture_root / part_name).read_text(encoding="utf-8")))
        rows.extend(part.rows)
    return rows
