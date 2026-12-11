"""Independent scenario inventory for backend model lease behavior."""

import json
from pathlib import Path
from typing import Any

_FIXTURE_PATH = Path(__file__).parents[3] / "fixtures" / "model_lease" / "behavior-scenarios.json"


def test_model_lease_behavior_scenario_inventory_is_closed() -> None:
    """Keep the behavior proof inventory independent from implementation tests."""
    document: dict[str, Any] = json.loads(_FIXTURE_PATH.read_text(encoding="utf-8"))

    assert document == {
        "schema_version": 1,
        "scenarios": [
            {
                "scenario_id": "persistence.user-separation",
                "proof_shape": "round-trip",
                "expected": "same model and owner may be leased independently by different authenticated users",
            },
            {
                "scenario_id": "persistence.db-clock-before",
                "proof_shape": "non-effect",
                "expected": "a lease remains active while db_now is before expires_at",
            },
            {
                "scenario_id": "persistence.db-clock-equality",
                "proof_shape": "mutation",
                "expected": "a lease is inactive when db_now equals expires_at",
            },
            {
                "scenario_id": "persistence.db-clock-after",
                "proof_shape": "non-effect",
                "expected": "a lease is inactive when db_now is after expires_at",
            },
            {
                "scenario_id": "persistence.reconnect-recovery",
                "proof_shape": "round-trip",
                "expected": "a committed lease remains readable and expiry-based after a new database engine connects",
            },
            {
                "scenario_id": "coordination.same-model-serial",
                "proof_shape": "concurrency",
                "expected": "a second holder enters only after the first same-model transaction releases",
            },
            {
                "scenario_id": "coordination.different-model-parallel",
                "proof_shape": "concurrency",
                "expected": "different model keys can be held concurrently",
            },
            {
                "scenario_id": "coordination.lock-timeout",
                "proof_shape": "mutation",
                "expected": "a blocked holder returns the closed coordination_timeout error",
            },
            {
                "scenario_id": "coordination.holder-rollback-release",
                "proof_shape": "non-effect",
                "expected": "a waiting holder enters after the current holder transaction rolls back",
            },
            {
                "scenario_id": "usecase.production-wiring",
                "proof_shape": "representative",
                "expected": "the acquire use case commits the lease inside the model coordination section",
            },
        ],
    }
