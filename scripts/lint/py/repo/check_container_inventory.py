"""Ensure the container design doc's service/volume table matches Compose files."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any, cast

import yaml
from pydantic import BaseModel, ConfigDict

DEV_COMPOSE_PATH = Path("containers/dev/compose.yaml")
PROD_COMPOSE_PATH = Path("containers/prod/compose.yaml")
DOC_PATH = Path("docs/cross-cutting/container/topology.md")

# regex: justified - extracts every backtick-quoted identifier from a markdown table row
BACKTICK_IDENTIFIER_PATTERN = re.compile(r"`([^`]+)`")
_NONE_CELL = "-"


class InventoryTable(BaseModel):
    """One doc table that must mirror a dev/prod Compose section pair."""

    model_config = ConfigDict(frozen=True)

    label: str
    doc_marker: str
    compose_key: str


TABLES: tuple[InventoryTable, ...] = (
    InventoryTable(label="services", doc_marker="container-inventory: services", compose_key="services"),
    InventoryTable(label="volumes", doc_marker="container-inventory: volumes", compose_key="volumes"),
)


def _load_compose_keys(compose_path: Path, compose_key: str) -> set[str]:
    data = cast(dict[str, Any], yaml.safe_load(compose_path.read_text(encoding="utf-8")))
    section: object = data.get(compose_key) or {}
    if not isinstance(section, dict):
        raise ValueError(f"{compose_path}: {compose_key!r} is not a mapping")
    return {str(key) for key in cast(dict[str, Any], section)}


def _table_rows(doc_path: Path, marker: str) -> list[list[str]]:
    lines = doc_path.read_text(encoding="utf-8").splitlines()
    marker_comment = f"<!-- {marker} -->"
    try:
        start = lines.index(marker_comment)
    except ValueError as exc:
        raise ValueError(f"{doc_path}: missing marker comment {marker_comment!r}") from exc
    rows: list[list[str]] = []
    header_seen = False
    for line in lines[start + 1 :]:
        stripped = line.strip()
        if not stripped.startswith("|"):
            if header_seen:
                break
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if not header_seen:
            header_seen = True
            continue
        if set("".join(cells)) <= {"-", " "}:
            continue
        rows.append(cells)
    return rows


def _doc_keys(doc_path: Path, marker: str, column: int) -> set[str]:
    keys: set[str] = set()
    for row in _table_rows(doc_path, marker):
        cell = row[column]
        if cell == _NONE_CELL:
            continue
        keys.update(BACKTICK_IDENTIFIER_PATTERN.findall(cell))
    return keys


def run_check(repo_root: Path) -> list[str]:
    """Return independent contract violations without performing I/O side effects."""
    issues: list[str] = []
    doc_path = repo_root / DOC_PATH
    for table in TABLES:
        try:
            dev_compose_keys = _load_compose_keys(repo_root / DEV_COMPOSE_PATH, table.compose_key)
            prod_compose_keys = _load_compose_keys(repo_root / PROD_COMPOSE_PATH, table.compose_key)
            dev_doc_keys = _doc_keys(doc_path, table.doc_marker, column=2)
            prod_doc_keys = _doc_keys(doc_path, table.doc_marker, column=3)
        except (OSError, ValueError) as error:
            issues.append(str(error))
            continue
        for deployment, compose_keys, doc_keys in (
            ("dev", dev_compose_keys, dev_doc_keys),
            ("prod", prod_compose_keys, prod_doc_keys),
        ):
            missing = sorted(compose_keys - doc_keys)
            extra = sorted(doc_keys - compose_keys)
            if missing:
                issues.append(
                    f"{doc_path} {table.label} table is missing {deployment} entries for: {', '.join(missing)}"
                )
            if extra:
                issues.append(
                    f"{doc_path} {table.label} table lists {deployment} entries that do not exist in Compose: "
                    f"{', '.join(extra)}"
                )
    return issues


def main() -> int:
    repo_root = Path(__file__).resolve().parents[4]
    issues = run_check(repo_root)
    if issues:
        for issue in issues:
            print(f"❌ {issue}", file=sys.stderr)
        return 1
    print("✅ Container doc service/volume table matches containers/dev and containers/prod Compose files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
