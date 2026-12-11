"""Generic invariant checks for contract-driven task splits."""

from __future__ import annotations

from collections.abc import Iterable

from .digests import item_id_digest, manifest_digest
from .models import (
    ContractItem,
    CriterionKind,
    SourceAssignment,
    SourceDisposition,
    SourceInventory,
    SourceSelection,
    TaskSplitManifest,
)
from .types import ExpectedSourceAssignment, TaskSplitExpectations


def _duplicates(values: Iterable[str]) -> set[str]:
    seen: set[str] = set()
    return {value for value in values if value in seen or seen.add(value) is not None}


def _cycle_nodes(dependencies: dict[str, set[str]]) -> set[str]:
    visiting: set[str] = set()
    visited: set[str] = set()
    cycles: set[str] = set()

    def visit(task_id: str, path: tuple[str, ...]) -> None:
        if task_id in visiting:
            cycles.update(path[path.index(task_id) :])
            return
        if task_id in visited:
            return
        visiting.add(task_id)
        for dependency in dependencies.get(task_id, set()):
            if dependency in dependencies:
                visit(dependency, (*path, dependency))
        visiting.remove(task_id)
        visited.add(task_id)

    for task_id in dependencies:
        visit(task_id, (task_id,))
    return cycles


def _check_tasks(manifest: TaskSplitManifest, expectations: TaskSplitExpectations) -> list[str]:
    issues: list[str] = []
    task_ids = [task.task_id for task in manifest.tasks]
    duplicate_tasks = _duplicates(task_ids)
    if duplicate_tasks:
        issues.append(f"task split duplicate tasks: {sorted(duplicate_tasks)}")
    known_tasks = set(task_ids)
    dependencies = {task.task_id: set(task.dependencies) for task in manifest.tasks}
    unknown_dependencies = sorted(
        {dependency for task in manifest.tasks for dependency in task.dependencies if dependency not in known_tasks}
    )
    if unknown_dependencies:
        issues.append(f"task split unknown dependencies: {unknown_dependencies}")
    self_dependencies = sorted(task.task_id for task in manifest.tasks if task.task_id in task.dependencies)
    if self_dependencies:
        issues.append(f"task split self dependencies: {self_dependencies}")
    cycles = sorted(_cycle_nodes(dependencies))
    if cycles:
        issues.append(f"task split dependency cycles: {cycles}")

    actual_dependencies = {task.task_id: frozenset(task.dependencies) for task in manifest.tasks}
    if actual_dependencies != expectations.task_dependencies:
        issues.append("task split task dependency mismatch")
    actual_integration_only = frozenset(task.task_id for task in manifest.tasks if task.integration_only)
    if actual_integration_only != expectations.integration_only_tasks:
        issues.append("task split integration-only task mismatch")
    return issues


def _expected_criterion_id(
    expectations: TaskSplitExpectations,
    kind: CriterionKind,
    owner: str,
    item_id: str,
) -> str | None:
    template = expectations.criterion_id_templates.get(kind)
    if template is None:
        return None
    return template.format(owner=owner, item_id=item_id)


def _check_items(
    manifest: TaskSplitManifest,
    items: list[ContractItem],
    expectations: TaskSplitExpectations,
) -> tuple[list[str], dict[str, str]]:
    issues: list[str] = []
    item_ids = [item.item_id for item in items]
    duplicate_items = _duplicates(item_ids)
    if duplicate_items:
        issues.append(f"task split duplicate items: {sorted(duplicate_items)}")
    actual_owners = {item.item_id: item.implementation_owner for item in items}
    expected_ids = expectations.item_owners.keys()
    missing_items = sorted(expected_ids - actual_owners.keys())
    unknown_items = sorted(actual_owners.keys() - expected_ids)
    if missing_items:
        issues.append(f"task split missing items: {missing_items}")
    if unknown_items:
        issues.append(f"task split unknown items: {unknown_items}")
    wrong_owners = sorted(
        item_id
        for item_id, owner in expectations.item_owners.items()
        if actual_owners.get(item_id) not in {None, owner}
    )
    if wrong_owners:
        issues.append(f"task split wrong owners: {wrong_owners}")

    required_kinds = set(CriterionKind)
    known_tasks = {task.task_id for task in manifest.tasks}
    for item in items:
        owner = item.implementation_owner
        if owner not in known_tasks:
            issues.append(f"task split item has unknown owner: {item.item_id}")
        if owner in expectations.integration_only_tasks:
            issues.append(f"task split semantic item assigned to integration-only task: {item.item_id}")
        actual_kinds = [criterion.kind for criterion in item.criteria]
        if set(actual_kinds) != required_kinds or len(actual_kinds) != len(required_kinds):
            issues.append(f"task split criteria mismatch for {item.item_id}")
            continue
        for criterion in item.criteria:
            expected_id = _expected_criterion_id(
                expectations,
                criterion.kind,
                owner,
                item.item_id,
            )
            if criterion.owner != owner or (expected_id is not None and criterion.criterion_id != expected_id):
                issues.append(f"task split criteria mismatch for {item.item_id}")
                break
    return issues, actual_owners


def _check_completion_evidence_requirements(
    items: list[ContractItem],
    expectations: TaskSplitExpectations,
) -> list[str]:
    if not expectations.completion_evidence_requirements:
        return []
    actual = {
        criterion.criterion_id: criterion.evidence_requirement
        for item in items
        for criterion in item.criteria
        if criterion.kind is CriterionKind.COMPLETION
    }
    expected = expectations.completion_evidence_requirements
    missing = sorted(expected.keys() - actual.keys())
    unknown = sorted(actual.keys() - expected.keys())
    changed = sorted(
        criterion_id
        for criterion_id, requirement in expected.items()
        if actual.get(criterion_id) not in {None, requirement}
    )
    details = [
        *([f"missing {missing}"] if missing else []),
        *([f"unknown {unknown}"] if unknown else []),
        *([f"changed {changed}"] if changed else []),
    ]
    if not details:
        return []
    return [f"task split completion evidence requirement mismatch: {'; '.join(details)}"]


def _check_integration(
    manifest: TaskSplitManifest,
    expectations: TaskSplitExpectations,
) -> list[str]:
    issues: list[str] = []
    criterion_ids = [criterion.criterion_id for criterion in manifest.integration_criteria]
    actual_criteria = set(criterion_ids)
    missing = sorted(expectations.integration_criteria - actual_criteria)
    unknown = sorted(actual_criteria - expectations.integration_criteria)
    if missing:
        issues.append(f"task split missing integration criteria: {missing}")
    if unknown:
        issues.append(f"task split unknown integration criteria: {unknown}")
    invalid_owners = sorted(
        criterion.criterion_id
        for criterion in manifest.integration_criteria
        if criterion.owner not in expectations.integration_only_tasks
    )
    if invalid_owners:
        issues.append(f"task split invalid integration criterion owners: {invalid_owners}")
    return issues


def _check_criterion_identities(
    manifest: TaskSplitManifest,
    items: list[ContractItem],
) -> list[str]:
    criterion_ids = [
        *(criterion.criterion_id for item in items for criterion in item.criteria),
        *(criterion.criterion_id for criterion in manifest.integration_criteria),
    ]
    duplicate_criteria = _duplicates(criterion_ids)
    if duplicate_criteria:
        return [f"task split duplicate criteria: {sorted(duplicate_criteria)}"]
    return []


def _inventory_map(
    inventories: list[SourceInventory],
) -> tuple[list[str], dict[str, SourceInventory]]:
    inventory_ids = [inventory.inventory_id for inventory in inventories]
    issues: list[str] = []
    duplicates = _duplicates(inventory_ids)
    if duplicates:
        issues.append(f"task split duplicate source inventories: {sorted(duplicates)}")
    return issues, {inventory.inventory_id: inventory for inventory in inventories}


def _check_inventories(
    manifest: TaskSplitManifest,
    inventories: list[SourceInventory],
    expectations: TaskSplitExpectations,
) -> tuple[list[str], dict[str, SourceInventory]]:
    issues, actual = _inventory_map(inventories)
    references = {reference.inventory_id: reference for reference in manifest.source_inventories}
    if len(references) != len(manifest.source_inventories):
        issues.append("task split duplicate source inventory references")
    expected_ids = expectations.source_inventories.keys()
    actual_ids = actual.keys()
    missing = sorted(expected_ids - actual_ids)
    unknown = sorted(actual_ids - expected_ids)
    if missing:
        issues.append(f"task split missing source inventories: {missing}")
    if unknown:
        issues.append(f"task split unknown source inventories: {unknown}")
    if references.keys() != actual.keys():
        issues.append("task split source inventory reference mismatch")
    for inventory_id, expected in expectations.source_inventories.items():
        inventory = actual.get(inventory_id)
        reference = references.get(inventory_id)
        if inventory is None or reference is None:
            continue
        if (
            inventory.semantic_digest != expected.semantic_digest
            or reference.semantic_digest != expected.semantic_digest
        ):
            issues.append(f"task split source semantic digest mismatch: {inventory_id}")
        if (
            len(inventory.item_ids) != expected.item_count
            or item_id_digest(inventory.item_ids) != expected.item_id_digest
        ):
            issues.append(f"task split source inventory mismatch: {inventory_id}")
    return issues, actual


def _selected_source_items(
    assignment: SourceAssignment,
    inventory: SourceInventory,
) -> tuple[set[str], str | None]:
    if assignment.selection is SourceSelection.ALL:
        if assignment.source_item_ids:
            return set(), "all selection must not list source items"
        return set(inventory.item_ids), None
    if not assignment.source_item_ids:
        return set(), "items selection requires source items"
    if len(assignment.source_item_ids) != len(set(assignment.source_item_ids)):
        return set(), "items selection contains duplicate source items"
    return set(assignment.source_item_ids), None


def _assignment_value(assignment: SourceAssignment) -> ExpectedSourceAssignment:
    return ExpectedSourceAssignment(
        disposition=assignment.disposition,
        contract_item_ids=frozenset(assignment.contract_item_ids),
        verification_owner=assignment.verification_owner,
    )


def _check_assignment_target(
    assignment: SourceAssignment,
    actual_owners: dict[str, str],
    integration_only_tasks: frozenset[str],
) -> str | None:
    unknown_items = sorted(set(assignment.contract_item_ids) - actual_owners.keys())
    if unknown_items:
        return f"unknown assigned contract items: {unknown_items}"
    target_owners = {actual_owners[item_id] for item_id in assignment.contract_item_ids if item_id in actual_owners}
    if assignment.disposition is SourceDisposition.IMPLEMENTATION:
        if not assignment.contract_item_ids or assignment.verification_owner not in target_owners:
            return "invalid implementation assignment"
    elif assignment.contract_item_ids or assignment.verification_owner not in integration_only_tasks:
        return "invalid nonimplementation assignment"
    return None


def _check_assignments(
    assignments: list[SourceAssignment],
    inventories: dict[str, SourceInventory],
    actual_owners: dict[str, str],
    expectations: TaskSplitExpectations,
) -> list[str]:
    issues: list[str] = []
    actual_assignments: dict[tuple[str, str], ExpectedSourceAssignment] = {}
    for index, assignment in enumerate(assignments):
        inventory = inventories.get(assignment.source_inventory_id)
        if inventory is None:
            issues.append(
                f"task split assignment {index} has unknown source inventory: {assignment.source_inventory_id}"
            )
            continue
        selected, selection_issue = _selected_source_items(assignment, inventory)
        if selection_issue is not None:
            issues.append(f"task split assignment {index} {selection_issue}")
            continue
        unknown_source_items = sorted(selected - inventory.item_ids)
        if unknown_source_items:
            issues.append(
                f"task split unknown source items for {assignment.source_inventory_id}: {unknown_source_items}"
            )
        target_issue = _check_assignment_target(
            assignment,
            actual_owners,
            expectations.integration_only_tasks,
        )
        if target_issue is not None:
            issues.append(f"task split assignment {index} {target_issue}")
        for source_item_id in selected:
            key = (assignment.source_inventory_id, source_item_id)
            if key in actual_assignments:
                issues.append(
                    f"task split duplicate source assignment: {assignment.source_inventory_id}:{source_item_id}"
                )
            actual_assignments[key] = _assignment_value(assignment)

    expected_source_keys = {
        (inventory.inventory_id, item_id) for inventory in inventories.values() for item_id in inventory.item_ids
    }
    missing = sorted(expected_source_keys - actual_assignments.keys())
    unknown = sorted(actual_assignments.keys() - expected_source_keys)
    if missing:
        issues.append(f"task split missing source assignments: {missing}")
    if unknown:
        issues.append(f"task split unknown source assignments: {unknown}")
    if actual_assignments != expectations.source_assignments:
        issues.append("task split source assignment mismatch")
    return issues


def check_task_split(
    manifest: TaskSplitManifest,
    items: list[ContractItem],
    assignments: list[SourceAssignment],
    inventories: list[SourceInventory],
    expectations: TaskSplitExpectations,
) -> list[str]:
    """Return generic and independent-expectation issues without doing I/O."""
    issues: list[str] = []
    if manifest.expectation_adapter != expectations.adapter_id:
        issues.append("task split expectation adapter mismatch")
    issues.extend(_check_tasks(manifest, expectations))
    item_issues, actual_owners = _check_items(manifest, items, expectations)
    issues.extend(item_issues)
    issues.extend(_check_completion_evidence_requirements(items, expectations))
    issues.extend(_check_integration(manifest, expectations))
    issues.extend(_check_criterion_identities(manifest, items))
    inventory_issues, inventory_map = _check_inventories(
        manifest,
        inventories,
        expectations,
    )
    issues.extend(inventory_issues)
    issues.extend(
        _check_assignments(
            assignments,
            inventory_map,
            actual_owners,
            expectations,
        )
    )
    actual_manifest_digest = manifest_digest(manifest, items, assignments)
    if actual_manifest_digest != expectations.required_manifest_digest:
        issues.append("task split manifest semantic digest mismatch")
    return issues
