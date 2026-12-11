"""Repository tests for active task split contracts."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from scripts.packages.task_split_contract.models import (
    LifecycleState,
    SourceInventory,
    TaskSplitManifest,
)
from scripts.packages.task_split_contract.repository import (
    TaskSplitAdapter,
    check_manifest,
    check_registry,
)
from tests.unit.scripts.test_task_split_contract import (
    _assignments,
    _expectations,
    _has_issue,
    _inventories,
    _items,
    _manifest,
)


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def _write_registry_fixture(root: Path, manifest: TaskSplitManifest) -> None:
    manifest_path = root / "manifest.json"
    _write_json(manifest_path, manifest.model_dump(mode="json"))
    _write_json(root / "items.json", {"items": [item.model_dump(mode="json") for item in _items()]})
    _write_json(
        root / "assignments.json",
        {"assignments": [assignment.model_dump(mode="json") for assignment in _assignments()]},
    )
    _write_json(
        root / "config/task-splits/registry.json",
        {
            "schema_version": "1",
            "splits": [
                {
                    "manifest_path": "manifest.json",
                    "adapter_id": "example-adapter",
                }
            ],
        },
    )


def test_empty_registry_still_has_a_valid_entrypoint(tmp_path: Path) -> None:
    _write_json(
        tmp_path / "config/task-splits/registry.json",
        {"schema_version": "1", "splits": []},
    )
    assert check_registry(tmp_path, {}) == []


def test_active_registry_rejects_missing_adapter(tmp_path: Path) -> None:
    _write_registry_fixture(tmp_path, _manifest())
    issues = check_registry(tmp_path, {})
    assert _has_issue(issues, "adapter is unavailable")


def _load_file_source_inventories(root: Path) -> list[SourceInventory]:
    return [SourceInventory.model_validate_json((root / "source-inventory.json").read_text(encoding="utf-8"))]


def _file_source_adapter() -> TaskSplitAdapter:
    return TaskSplitAdapter(
        expectations=_expectations(),
        load_source_inventories=_load_file_source_inventories,
    )


def _check_registry_with_file_source(
    root: Path,
    adapter: TaskSplitAdapter,
) -> list[str]:
    return check_registry(root, {"example-adapter": adapter})


def _check_manifest_with_file_source(
    root: Path,
    adapter: TaskSplitAdapter,
) -> list[str]:
    return check_manifest(root, Path("manifest.json"), adapter)


PublicCheck = Callable[[Path, TaskSplitAdapter], list[str]]


def _write_valid_source_inventory(root: Path) -> None:
    source_inventory = _inventories()[0]
    (root / "source-inventory.json").write_text(
        source_inventory.model_dump_json(),
        encoding="utf-8",
    )


@pytest.mark.parametrize(
    "public_check",
    [_check_registry_with_file_source, _check_manifest_with_file_source],
    ids=["registry", "manifest"],
)
def test_public_checks_accept_valid_source_inventory(
    tmp_path: Path,
    public_check: PublicCheck,
) -> None:
    _write_registry_fixture(tmp_path, _manifest())
    _write_valid_source_inventory(tmp_path)
    assert public_check(tmp_path, _file_source_adapter()) == []


@pytest.mark.parametrize(
    "public_check",
    [_check_registry_with_file_source, _check_manifest_with_file_source],
    ids=["registry", "manifest"],
)
@pytest.mark.parametrize(
    "source_content",
    [
        None,
        "{",
        json.dumps({"inventory_id": "source"}),
    ],
    ids=["missing", "malformed", "schema-invalid"],
)
def test_public_source_inventory_load_failures_return_issues(
    tmp_path: Path,
    public_check: PublicCheck,
    source_content: str | None,
) -> None:
    _write_registry_fixture(tmp_path, _manifest())
    if source_content is not None:
        (tmp_path / "source-inventory.json").write_text(
            source_content,
            encoding="utf-8",
        )
    issues = public_check(tmp_path, _file_source_adapter())
    assert _has_issue(issues, "source inventory load failed"), issues


@pytest.mark.parametrize(
    "public_check",
    [_check_registry_with_file_source, _check_manifest_with_file_source],
    ids=["registry", "manifest"],
)
@pytest.mark.parametrize(
    "artifact_case",
    ["missing", "malformed", "schema-invalid", "repository-escape"],
)
def test_public_manifest_artifact_load_failures_return_issues(
    tmp_path: Path,
    public_check: PublicCheck,
    artifact_case: str,
) -> None:
    manifest = _manifest()
    _write_registry_fixture(tmp_path, manifest)
    _write_valid_source_inventory(tmp_path)
    if artifact_case == "missing":
        manifest.item_parts = [Path("missing-items.json")]
        _write_json(tmp_path / "manifest.json", manifest.model_dump(mode="json"))
    elif artifact_case == "malformed":
        (tmp_path / "items.json").write_text("{", encoding="utf-8")
    elif artifact_case == "schema-invalid":
        _write_json(tmp_path / "items.json", {"items": []})
    else:
        manifest.item_parts = [Path("../outside-items.json")]
        _write_json(tmp_path / "manifest.json", manifest.model_dump(mode="json"))
    issues = public_check(tmp_path, _file_source_adapter())
    assert _has_issue(issues, "artifact load failed"), issues


def test_registry_rejects_draft_manifest(tmp_path: Path) -> None:
    manifest = _manifest(lifecycle=LifecycleState.DRAFT)
    _write_registry_fixture(tmp_path, manifest)
    issues = check_registry(tmp_path, {})
    assert _has_issue(issues, "manifest must be active")
