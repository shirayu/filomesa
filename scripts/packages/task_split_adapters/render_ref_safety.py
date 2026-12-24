"""Independently reviewed expectations for the render-ref-safety task split.

Expected tasks, owners, and assignments are written out here on purpose. Do not
derive them from the manifest or the other split artifacts.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict

from scripts.packages.task_split_contract.digests import semantic_digest
from scripts.packages.task_split_contract.models import CriterionKind, SourceDisposition, SourceInventory
from scripts.packages.task_split_contract.repository import TaskSplitAdapter
from scripts.packages.task_split_contract.types import (
    ExpectedSourceAssignment,
    SourceInventoryExpectation,
    TaskSplitExpectations,
)

ADAPTER_ID = "render-ref-safety"
INVENTORY_ID = "render-ref-safety-requirements"
INVENTORY_PATH = Path("config/task-splits/render-ref-safety/source-inventory.json")


class _InventoryRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row_id: str
    requirement: str


class _InventoryDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    inventory_id: str
    rows: list[_InventoryRow]


def _load_source_inventories(root: Path) -> list[SourceInventory]:
    document = _InventoryDocument.model_validate_json((root / INVENTORY_PATH).read_text(encoding="utf-8"))
    row_ids = [row.row_id for row in document.rows]
    if len(row_ids) != len(set(row_ids)):
        raise ValueError("render-ref-safety source inventory has duplicate rows")
    return [
        SourceInventory(
            inventory_id=document.inventory_id,
            semantic_digest=semantic_digest(document.model_dump(mode="json")),
            item_ids=frozenset(row_ids),
        )
    ]


_ITEM_SOURCES = {
    "render-ref.composer-scope": ("01-01", "R01"),
    "render-ref.pending-presentation": ("01-01", "R02"),
    "render-ref.chat-owners": ("01-02", "R03"),
    "render-ref.non-chat-owners": ("01-03", "R04"),
    "render-ref.non-ref-findings": ("01-04", "R05"),
    "render-ref.lint-gate": ("01-05", "R06"),
}


def _source_assignments() -> dict[tuple[str, str], ExpectedSourceAssignment]:
    assignments = {
        (INVENTORY_ID, row_id): ExpectedSourceAssignment(
            disposition=SourceDisposition.IMPLEMENTATION,
            contract_item_ids=frozenset({item_id}),
            verification_owner=owner,
        )
        for item_id, (owner, row_id) in _ITEM_SOURCES.items()
    }
    assignments[(INVENTORY_ID, "R07")] = ExpectedSourceAssignment(
        disposition=SourceDisposition.INTEGRATION,
        contract_item_ids=frozenset(),
        verification_owner="integration",
    )
    return assignments


RENDER_REF_SAFETY_ADAPTER = TaskSplitAdapter(
    expectations=TaskSplitExpectations(
        adapter_id=ADAPTER_ID,
        required_manifest_digest="1de8897c237aa8f4b70f8d9095c97323ca6dc676e40eead78d5df7b04ccd2fe6",
        task_dependencies={
            "01-01": frozenset(),
            "01-02": frozenset({"01-01"}),
            "01-03": frozenset({"01-02"}),
            "01-04": frozenset({"01-03"}),
            "01-05": frozenset({"01-04"}),
            "integration": frozenset({"01-05"}),
        },
        item_owners={item_id: owner for item_id, (owner, _) in _ITEM_SOURCES.items()},
        integration_criteria=frozenset({"acceptance.render-ref-safety"}),
        integration_only_tasks=frozenset({"integration"}),
        source_inventories={
            INVENTORY_ID: SourceInventoryExpectation(
                semantic_digest="16f49099d99c42de05a6ea871294ed55aae2d3c7ae3f5903d250dfbe276b2b92",
                item_count=7,
                item_id_digest="773ad78540f64e70f7e554fd2bbe7d7400aeb13ab2326de329520df7239d6770",
            )
        },
        source_assignments=_source_assignments(),
        criterion_id_templates={
            CriterionKind.IMPLEMENTATION: "{owner}.impl.{item_id}",
            CriterionKind.TEST: "{owner}.test.{item_id}",
            CriterionKind.COMPLETION: "{owner}.done.{item_id}",
        },
    ),
    load_source_inventories=_load_source_inventories,
)
