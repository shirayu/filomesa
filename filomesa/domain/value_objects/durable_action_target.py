"""Canonical serialization and digest operations for durable action targets."""

import hashlib
import json
from typing import Any

from filomesa.domain.value_objects.durable_action_contract import DurableActionTarget


def canonical_action_target(target: DurableActionTarget) -> dict[str, Any]:
    return target.model_dump(mode="json")


def durable_action_target_digest(target: DurableActionTarget) -> str:
    encoded = json.dumps(
        canonical_action_target(target),
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def edited_content_digest(content: str | None) -> str | None:
    if content is None:
        return None
    return hashlib.sha256(content.encode("utf-8")).hexdigest()
