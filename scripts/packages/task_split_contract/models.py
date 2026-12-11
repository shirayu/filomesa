"""Closed Pydantic models for active task split manifests."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

Identity = str
Digest = str


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LifecycleState(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"


class SchemaVersion(StrEnum):
    V1 = "1"


class CriterionKind(StrEnum):
    IMPLEMENTATION = "implementation"
    TEST = "test"
    COMPLETION = "completion"


class SourceDisposition(StrEnum):
    IMPLEMENTATION = "implementation"
    REVALIDATED_EVIDENCE = "revalidated-evidence"
    INTEGRATION = "integration"


class SourceSelection(StrEnum):
    ITEMS = "items"
    ALL = "all"


class TaskDefinition(StrictModel):
    task_id: Identity = Field(pattern=r"^\S(?:.*\S)?$")
    dependencies: list[Identity]
    integration_only: bool = False


class Criterion(StrictModel):
    criterion_id: Identity = Field(pattern=r"^\S(?:.*\S)?$")
    kind: CriterionKind
    owner: Identity = Field(pattern=r"^\S(?:.*\S)?$")
    evidence_requirement: str = Field(min_length=1)


class ContractItem(StrictModel):
    item_id: Identity = Field(pattern=r"^[a-z][a-z0-9-]*(?:\.[a-z0-9-]+)+$")
    authoritative_contract: str = Field(min_length=1)
    independent_proof: str = Field(min_length=1)
    implementation_owner: Identity = Field(pattern=r"^\S(?:.*\S)?$")
    criteria: list[Criterion] = Field(min_length=1)


class ContractItemDocument(StrictModel):
    items: list[ContractItem] = Field(min_length=1)


class IntegrationCriterion(StrictModel):
    criterion_id: Identity = Field(pattern=r"^\S(?:.*\S)?$")
    owner: Identity = Field(pattern=r"^\S(?:.*\S)?$")
    authoritative_input: str = Field(min_length=1)
    expected_proof: str = Field(min_length=1)


class SourceInventoryReference(StrictModel):
    inventory_id: Identity = Field(pattern=r"^\S(?:.*\S)?$")
    semantic_digest: Digest = Field(pattern=r"^[0-9a-f]{64}$")


class SourceInventory(StrictModel):
    inventory_id: Identity = Field(pattern=r"^\S(?:.*\S)?$")
    semantic_digest: Digest = Field(pattern=r"^[0-9a-f]{64}$")
    item_ids: frozenset[Identity] = Field(min_length=1)


class SourceAssignment(StrictModel):
    source_inventory_id: Identity = Field(pattern=r"^\S(?:.*\S)?$")
    selection: SourceSelection
    source_item_ids: list[Identity]
    disposition: SourceDisposition
    contract_item_ids: list[Identity]
    verification_owner: Identity = Field(pattern=r"^\S(?:.*\S)?$")


class SourceAssignmentDocument(StrictModel):
    assignments: list[SourceAssignment] = Field(min_length=1)


class TaskSplitManifest(StrictModel):
    schema_version: SchemaVersion
    split_id: Identity = Field(pattern=r"^[a-z0-9][a-z0-9.-]+$")
    lifecycle: LifecycleState
    expectation_adapter: Identity = Field(pattern=r"^[a-z0-9][a-z0-9.-]+$")
    source_inventories: list[SourceInventoryReference] = Field(min_length=1)
    tasks: list[TaskDefinition] = Field(min_length=1)
    item_parts: list[Path] = Field(min_length=1)
    source_assignment_parts: list[Path] = Field(min_length=1)
    integration_criteria: list[IntegrationCriterion] = Field(min_length=1)


class RegistryEntry(StrictModel):
    manifest_path: Path
    adapter_id: Identity = Field(pattern=r"^[a-z0-9][a-z0-9.-]+$")


class Registry(StrictModel):
    schema_version: SchemaVersion
    splits: list[RegistryEntry]
