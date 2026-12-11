"""Mutation-sensitive tests for the reusable task split contract."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import ValidationError

from scripts.lint.py.repo.check_task_split_contracts import run_check
from scripts.packages.task_split_contract.checker import check_task_split
from scripts.packages.task_split_contract.digests import manifest_digest
from scripts.packages.task_split_contract.models import (
    ContractItem,
    Criterion,
    CriterionKind,
    LifecycleState,
    SourceAssignment,
    SourceDisposition,
    SourceInventory,
    SourceSelection,
    TaskDefinition,
    TaskSplitManifest,
)
from scripts.packages.task_split_contract.types import (
    ExpectedSourceAssignment,
    SourceInventoryExpectation,
    TaskSplitExpectations,
)

SOURCE_DIGEST = "1" * 64
MANIFEST_DIGEST = "851a78dce592c62e8f6b81bee22b93b73d88d215b4b8b0bae8c84187d9d81979"
REPO_ROOT = Path(__file__).resolve().parents[3]


def _manifest(
    *,
    lifecycle: LifecycleState = LifecycleState.ACTIVE,
) -> TaskSplitManifest:
    return TaskSplitManifest.model_validate(
        {
            "schema_version": "1",
            "split_id": "example-split",
            "lifecycle": lifecycle,
            "expectation_adapter": "example-adapter",
            "source_inventories": [
                {
                    "inventory_id": "source",
                    "semantic_digest": SOURCE_DIGEST,
                }
            ],
            "tasks": [
                {
                    "task_id": "task-a",
                    "dependencies": [],
                    "integration_only": False,
                },
                {
                    "task_id": "task-b",
                    "dependencies": ["task-a"],
                    "integration_only": False,
                },
                {
                    "task_id": "task-integration",
                    "dependencies": ["task-b"],
                    "integration_only": True,
                },
            ],
            "item_parts": ["items.json"],
            "source_assignment_parts": ["assignments.json"],
            "integration_criteria": [
                {
                    "criterion_id": "acceptance.example",
                    "owner": "task-integration",
                    "authoritative_input": "Independent acceptance input",
                    "expected_proof": "Production acceptance proof",
                }
            ],
        }
    )


def _items() -> list[ContractItem]:
    return [
        ContractItem(
            item_id="contract.example",
            authoritative_contract="Independent contract",
            independent_proof="Independent proof",
            implementation_owner="task-a",
            criteria=[
                Criterion(
                    criterion_id="task-a.impl.contract.example",
                    kind=CriterionKind.IMPLEMENTATION,
                    owner="task-a",
                    evidence_requirement="Implementation evidence",
                ),
                Criterion(
                    criterion_id="task-a.test.contract.example",
                    kind=CriterionKind.TEST,
                    owner="task-a",
                    evidence_requirement="Test evidence",
                ),
                Criterion(
                    criterion_id="task-a.done.contract.example",
                    kind=CriterionKind.COMPLETION,
                    owner="task-a",
                    evidence_requirement="Completion evidence",
                ),
            ],
        )
    ]


def _assignments() -> list[SourceAssignment]:
    return [
        SourceAssignment(
            source_inventory_id="source",
            selection=SourceSelection.ALL,
            source_item_ids=[],
            disposition=SourceDisposition.IMPLEMENTATION,
            contract_item_ids=["contract.example"],
            verification_owner="task-a",
        )
    ]


def _inventories() -> list[SourceInventory]:
    return [
        SourceInventory(
            inventory_id="source",
            semantic_digest=SOURCE_DIGEST,
            item_ids=frozenset({"source.example"}),
        )
    ]


def _expectations() -> TaskSplitExpectations:
    return TaskSplitExpectations(
        adapter_id="example-adapter",
        required_manifest_digest=MANIFEST_DIGEST,
        task_dependencies={
            "task-a": frozenset(),
            "task-b": frozenset({"task-a"}),
            "task-integration": frozenset({"task-b"}),
        },
        item_owners={"contract.example": "task-a"},
        integration_criteria=frozenset({"acceptance.example"}),
        integration_only_tasks=frozenset({"task-integration"}),
        source_inventories={
            "source": SourceInventoryExpectation(
                semantic_digest=SOURCE_DIGEST,
                item_count=1,
                item_id_digest="c66bb28a7bea41627178b54311e01964bad7fbf29f6bc6b84f9dec07963ce5eb",
            )
        },
        source_assignments={
            ("source", "source.example"): ExpectedSourceAssignment(
                disposition=SourceDisposition.IMPLEMENTATION,
                contract_item_ids=frozenset({"contract.example"}),
                verification_owner="task-a",
            )
        },
        criterion_id_templates={
            CriterionKind.IMPLEMENTATION: "{owner}.impl.{item_id}",
            CriterionKind.TEST: "{owner}.test.{item_id}",
            CriterionKind.COMPLETION: "{owner}.done.{item_id}",
        },
    )


def _issues(
    manifest: TaskSplitManifest | None = None,
    items: list[ContractItem] | None = None,
) -> list[str]:
    return check_task_split(
        manifest or _manifest(),
        items or _items(),
        _assignments(),
        _inventories(),
        _expectations(),
    )


def _has_issue(issues: list[str], expected: str) -> bool:
    return any(expected in issue for issue in issues)


def test_minimal_generic_contract_passes() -> None:
    assert _issues() == []


def test_checked_in_registry_passes() -> None:
    assert run_check(REPO_ROOT) == []


def _set_unknown_dependency(tasks: list[TaskDefinition]) -> None:
    tasks[0].dependencies = ["unknown-task"]


def _set_self_dependency(tasks: list[TaskDefinition]) -> None:
    tasks[0].dependencies = ["task-a"]


def _set_dependency_cycle(tasks: list[TaskDefinition]) -> None:
    tasks[0].dependencies = ["task-b"]


DependencyMutation = Callable[[list[TaskDefinition]], None]


@pytest.mark.parametrize(
    ("mutation", "expected_issue"),
    [
        (_set_unknown_dependency, "unknown dependencies"),
        (_set_self_dependency, "self dependencies"),
        (_set_dependency_cycle, "dependency cycles"),
    ],
    ids=["unknown-dependency", "self-dependency", "dependency-cycle"],
)
def test_dependency_mutations_fail(
    mutation: DependencyMutation,
    expected_issue: str,
) -> None:
    manifest = _manifest()
    mutation(manifest.tasks)
    assert _has_issue(_issues(manifest), expected_issue)


def test_duplicate_item_fails() -> None:
    items = _items()
    items.append(items[0].model_copy(deep=True))
    assert _has_issue(_issues(items=items), "duplicate items")


def test_missing_owner_is_rejected_by_schema() -> None:
    value = _items()[0].model_dump(mode="json")
    del value["implementation_owner"]
    with pytest.raises(ValidationError):
        ContractItem.model_validate(value)


def test_integration_only_owner_fails() -> None:
    items = _items()
    items[0].implementation_owner = "task-integration"
    for criterion in items[0].criteria:
        criterion.owner = "task-integration"
        criterion.criterion_id = criterion.criterion_id.replace(
            "task-a",
            "task-integration",
        )
    assert _has_issue(_issues(items=items), "integration-only task")


def test_missing_criterion_fails() -> None:
    items = _items()
    items[0].criteria.pop()
    assert _has_issue(_issues(items=items), "criteria mismatch")


def test_wrong_owner_fails() -> None:
    items = _items()
    items[0].implementation_owner = "task-b"
    assert _has_issue(_issues(items=items), "wrong owners")


def _issues_for_criterion_collision(
    manifest: TaskSplitManifest,
    items: list[ContractItem],
    expectations: TaskSplitExpectations,
) -> list[str]:
    expectations.required_manifest_digest = manifest_digest(
        manifest,
        items,
        _assignments(),
    )
    return check_task_split(
        manifest,
        items,
        _assignments(),
        _inventories(),
        expectations,
    )


def test_criterion_ids_are_unique_within_one_item() -> None:
    manifest = _manifest()
    items = _items()
    items[0].criteria[1].criterion_id = items[0].criteria[0].criterion_id
    expectations = _expectations()
    expectations.criterion_id_templates[CriterionKind.TEST] = "{owner}.impl.{item_id}"
    issues = _issues_for_criterion_collision(manifest, items, expectations)
    assert _has_issue(issues, "duplicate criteria"), issues


def test_criterion_ids_are_unique_across_items() -> None:
    manifest = _manifest()
    items = _items()
    second_item = items[0].model_copy(deep=True)
    second_item.item_id = "contract.second"
    items.append(second_item)
    for item in items:
        item.criteria[0].criterion_id = "task-a.impl.shared"
    expectations = _expectations()
    expectations.item_owners[second_item.item_id] = "task-a"
    expectations.criterion_id_templates[CriterionKind.IMPLEMENTATION] = "task-a.impl.shared"
    issues = _issues_for_criterion_collision(manifest, items, expectations)
    assert _has_issue(issues, "duplicate criteria"), issues


def test_item_and_integration_criterion_ids_share_one_namespace() -> None:
    manifest = _manifest()
    items = _items()
    items[0].criteria[0].criterion_id = "acceptance.example"
    expectations = _expectations()
    expectations.criterion_id_templates[CriterionKind.IMPLEMENTATION] = "acceptance.example"
    issues = _issues_for_criterion_collision(manifest, items, expectations)
    assert _has_issue(issues, "duplicate criteria"), issues


def test_criterion_ids_are_unique_across_integration_criteria() -> None:
    manifest = _manifest()
    manifest.integration_criteria.append(manifest.integration_criteria[0].model_copy(deep=True))
    items = _items()
    expectations = _expectations()
    issues = _issues_for_criterion_collision(manifest, items, expectations)
    assert _has_issue(issues, "duplicate criteria"), issues
