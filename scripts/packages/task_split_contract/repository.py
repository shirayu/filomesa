"""Repository loading and active task split contract checks."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from .checker import check_task_split
from .models import (
    ContractItem,
    ContractItemDocument,
    LifecycleState,
    Registry,
    RegistryEntry,
    SourceAssignment,
    SourceAssignmentDocument,
    SourceInventory,
    TaskSplitManifest,
)
from .types import TaskSplitExpectations

DEFAULT_REGISTRY_PATH = Path("config/task-splits/registry.json")


class TaskSplitAdapter(BaseModel):
    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        extra="forbid",
        frozen=True,
    )

    expectations: TaskSplitExpectations
    load_source_inventories: Callable[[Path], list[SourceInventory]]


def _load_source_inventories(
    root: Path,
    adapter: TaskSplitAdapter,
) -> tuple[list[SourceInventory] | None, list[str]]:
    try:
        return adapter.load_source_inventories(root), []
    except (OSError, ValueError, json.JSONDecodeError, ValidationError) as exc:
        return None, [f"task split source inventory load failed: {exc}"]


def _load[ModelT: BaseModel](path: Path, model: type[ModelT]) -> ModelT:
    value = json.loads(path.read_text(encoding="utf-8"))
    return model.model_validate(value)


def _confined_path(root: Path, path: Path, *, relative_to: Path | None = None) -> Path:
    base = relative_to if relative_to is not None else root
    resolved = (base / path).resolve()
    resolved.relative_to(root.resolve())
    return resolved


def _load_parts[ModelT: BaseModel](
    root: Path,
    manifest_path: Path,
    paths: list[Path],
    model: type[ModelT],
) -> list[ModelT]:
    return [
        _load(
            _confined_path(root, path, relative_to=manifest_path.parent),
            model,
        )
        for path in paths
    ]


def _load_manifest_artifacts(
    root: Path,
    manifest_path: Path,
    manifest: TaskSplitManifest,
) -> tuple[list[ContractItem], list[SourceAssignment]]:
    item_documents = _load_parts(
        root,
        manifest_path,
        manifest.item_parts,
        ContractItemDocument,
    )
    assignment_documents = _load_parts(
        root,
        manifest_path,
        manifest.source_assignment_parts,
        SourceAssignmentDocument,
    )
    return (
        [item for document in item_documents for item in document.items],
        [assignment for document in assignment_documents for assignment in document.assignments],
    )


def _check_active_entry(
    root: Path,
    entry: RegistryEntry,
    manifest: TaskSplitManifest,
    items: list[ContractItem],
    assignments: list[SourceAssignment],
    adapters: Mapping[str, TaskSplitAdapter],
) -> list[str]:
    issues: list[str] = []
    if manifest.lifecycle is not LifecycleState.ACTIVE:
        return ["task split registry manifest must be active"]
    if entry.adapter_id != manifest.expectation_adapter:
        issues.append("task split registry adapter mismatch")
    adapter = adapters.get(entry.adapter_id)
    if adapter is None:
        return [*issues, f"task split expectation adapter is unavailable: {entry.adapter_id}"]
    inventories, inventory_issues = _load_source_inventories(root, adapter)
    if inventories is None:
        return [*issues, *inventory_issues]
    issues.extend(
        check_task_split(
            manifest,
            items,
            assignments,
            inventories,
            adapter.expectations,
        )
    )
    return issues


def _check_entry(
    root: Path,
    entry: RegistryEntry,
    adapters: Mapping[str, TaskSplitAdapter],
) -> list[str]:
    try:
        manifest_path = _confined_path(root, entry.manifest_path)
        manifest = _load(manifest_path, TaskSplitManifest)
        items, assignments = _load_manifest_artifacts(root, manifest_path, manifest)
    except (OSError, ValueError, json.JSONDecodeError, ValidationError) as exc:
        return [f"task split artifact load failed: {exc}"]
    return _check_active_entry(root, entry, manifest, items, assignments, adapters)


def _registry_split_ids(
    root: Path,
    registry: Registry,
) -> list[str]:
    split_ids: list[str] = []
    for entry in registry.splits:
        try:
            manifest_path = _confined_path(root, entry.manifest_path)
            split_ids.append(_load(manifest_path, TaskSplitManifest).split_id)
        except OSError, ValueError, json.JSONDecodeError, ValidationError:
            continue
    return split_ids


def _duplicate_registry_issues(
    registry: Registry,
    split_ids: list[str],
) -> list[str]:
    manifest_paths = [str(entry.manifest_path) for entry in registry.splits]
    duplicate_paths = {path for index, path in enumerate(manifest_paths) if path in manifest_paths[:index]}
    issues = [f"task split registry has duplicate manifests: {sorted(duplicate_paths)}"] if duplicate_paths else []
    duplicate_split_ids = {split_id for index, split_id in enumerate(split_ids) if split_id in split_ids[:index]}
    if duplicate_split_ids:
        issues.append(f"task split registry has duplicate split identities: {sorted(duplicate_split_ids)}")
    return issues


def check_registry(
    root: Path,
    adapters: Mapping[str, TaskSplitAdapter],
    registry_path: Path = DEFAULT_REGISTRY_PATH,
) -> list[str]:
    """Load registered active splits and return issues without repository mutation."""
    try:
        resolved_registry = _confined_path(root, registry_path)
        registry = _load(resolved_registry, Registry)
    except (OSError, ValueError, json.JSONDecodeError, ValidationError) as exc:
        return [f"task split registry load failed: {exc}"]
    issues = _duplicate_registry_issues(registry, _registry_split_ids(root, registry))
    for entry in registry.splits:
        issues.extend(_check_entry(root, entry, adapters))
    return issues


def check_manifest(
    root: Path,
    manifest_path: Path,
    adapter: TaskSplitAdapter,
) -> list[str]:
    """Check one active manifest without requiring registry wiring."""
    try:
        resolved_manifest = _confined_path(root, manifest_path)
        manifest = _load(resolved_manifest, TaskSplitManifest)
        items, assignments = _load_manifest_artifacts(root, resolved_manifest, manifest)
    except (OSError, ValueError, json.JSONDecodeError, ValidationError) as exc:
        return [f"task split artifact load failed: {exc}"]
    if manifest.lifecycle is not LifecycleState.ACTIVE:
        return ["task split manifest must be active"]
    inventories, inventory_issues = _load_source_inventories(root, adapter)
    if inventories is None:
        return inventory_issues
    return check_task_split(
        manifest,
        items,
        assignments,
        inventories,
        adapter.expectations,
    )
