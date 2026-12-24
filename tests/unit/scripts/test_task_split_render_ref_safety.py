"""Mutation tests for the registered render-ref-safety task split."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from scripts.lint.py.repo.check_task_split_contracts import run_check

REPO_ROOT = Path(__file__).resolve().parents[3]
SPLITS = Path("config/task-splits")


def _copy_splits(tmp_path: Path) -> Path:
    shutil.copytree(REPO_ROOT / SPLITS, tmp_path / SPLITS)
    return tmp_path / SPLITS / "render-ref-safety"


def test_registered_split_is_valid(tmp_path: Path) -> None:
    _copy_splits(tmp_path)

    assert run_check(tmp_path) == []


@pytest.mark.parametrize(
    ("file_name", "old", "new", "expected_issue"),
    [
        (
            "items.json",
            '"implementation_owner": "01-02"',
            '"implementation_owner": "01-03"',
            "task split wrong owners: ['render-ref.chat-owners']",
        ),
        (
            "source-inventory.json",
            "The pending remote presentation",
            "A pending remote presentation",
            "task split source semantic digest mismatch: render-ref-safety-requirements",
        ),
    ],
)
def test_mutated_split_is_rejected(tmp_path: Path, file_name: str, old: str, new: str, expected_issue: str) -> None:
    path = _copy_splits(tmp_path) / file_name
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")

    assert expected_issue in run_check(tmp_path)


def test_dropped_source_row_is_rejected(tmp_path: Path) -> None:
    path = _copy_splits(tmp_path) / "source-inventory.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["rows"] = [row for row in document["rows"] if row["row_id"] != "R07"]
    path.write_text(json.dumps(document), encoding="utf-8")

    assert "task split source inventory mismatch: render-ref-safety-requirements" in run_check(tmp_path)
