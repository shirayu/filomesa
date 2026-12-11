"""Independent expectation models consumed by the generic task split checker."""

from pydantic import Field

from .models import CriterionKind, SourceDisposition, StrictModel


class ExpectedSourceAssignment(StrictModel):
    disposition: SourceDisposition
    contract_item_ids: frozenset[str]
    verification_owner: str


class SourceInventoryExpectation(StrictModel):
    semantic_digest: str
    item_count: int
    item_id_digest: str


class TaskSplitExpectations(StrictModel):
    adapter_id: str
    required_manifest_digest: str
    task_dependencies: dict[str, frozenset[str]]
    item_owners: dict[str, str]
    integration_criteria: frozenset[str]
    integration_only_tasks: frozenset[str]
    source_inventories: dict[str, SourceInventoryExpectation]
    source_assignments: dict[tuple[str, str], ExpectedSourceAssignment]
    criterion_id_templates: dict[CriterionKind, str]
    completion_evidence_requirements: dict[str, str] = Field(default_factory=dict)
