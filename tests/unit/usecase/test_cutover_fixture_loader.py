"""Manifest closure tests for the cutover fixture loader."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.unit.usecase.cutover_fixture_loader import load_cutover_rows


def _write_manifest(root: Path, parts: list[str], **extra: object) -> Path:
    document = {"contract_version": 1, "parts": parts, **extra}
    manifest_path = root / "manifest.json"
    manifest_path.write_text(json.dumps(document), encoding="utf-8")
    return manifest_path


def _write_part(root: Path, name: str) -> None:
    (root / name).write_text(json.dumps({"rows": [{"row_id": name}]}), encoding="utf-8")


def test_loader_uses_manifest_part_set() -> None:
    root = Path("tests/fixtures/chat_runtime/cutover")
    rows = load_cutover_rows(root / "manifest.json")

    assert len(rows) == 348
    assert rows[0]["row_id"] == "cutover.001"


def test_loader_rejects_an_undeclared_part(tmp_path: Path) -> None:
    _write_part(tmp_path, "part-01.json")
    _write_part(tmp_path, "part-02.json")

    with pytest.raises(ValueError, match="undeclared part files: part-02.json"):
        load_cutover_rows(_write_manifest(tmp_path, ["part-01.json"]))


def test_loader_rejects_a_declared_but_missing_part(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="missing part files: part-01.json"):
        load_cutover_rows(_write_manifest(tmp_path, ["part-01.json"]))


def test_loader_rejects_duplicate_parts(tmp_path: Path) -> None:
    _write_part(tmp_path, "part-01.json")

    with pytest.raises(ValueError, match="duplicate part"):
        load_cutover_rows(_write_manifest(tmp_path, ["part-01.json", "./part-01.json"]))


@pytest.mark.parametrize(
    ("parts", "message"),
    [
        (["../part-01.json"], "escapes fixture root"),
        (["part-01.txt"], "must be JSON"),
    ],
)
def test_loader_rejects_invalid_part_paths(tmp_path: Path, parts: list[str], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        load_cutover_rows(_write_manifest(tmp_path, parts))


def test_manifest_rejects_historical_metadata(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        load_cutover_rows(_write_manifest(tmp_path, ["part-01.json"], candidate_base_commit="retired"))
