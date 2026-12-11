"""Stable task split digests with explicit non-semantic field exclusions."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from .models import ContractItem, SourceAssignment, TaskSplitManifest


def semantic_digest(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=True, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(payload).hexdigest()


def item_id_digest(item_ids: frozenset[str]) -> str:
    return semantic_digest(sorted(item_ids))


def manifest_digest(
    manifest: TaskSplitManifest,
    items: list[ContractItem],
    assignments: list[SourceAssignment],
) -> str:
    value = manifest.model_dump(mode="json")
    value.pop("lifecycle")
    value["items"] = sorted(
        (item.model_dump(mode="json") for item in items),
        key=lambda item: item["item_id"],
    )
    value["source_assignments"] = sorted(
        (assignment.model_dump(mode="json") for assignment in assignments),
        key=lambda assignment: (
            assignment["source_inventory_id"],
            assignment["selection"],
            assignment["source_item_ids"],
        ),
    )
    return semantic_digest(value)
