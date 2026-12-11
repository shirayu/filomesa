import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeGuard

import pytest

from scripts.packages.semantic_types.policy import (
    POLICY_PATH,
    build_policy_contract_artifact,
    check_artifact,
    load_policy,
    render_artifact,
    render_frontend_brands,
    render_policy_contract_artifact,
    render_policy_contract_digest,
)


def _is_json_object(value: object) -> TypeGuard[dict[str, Any]]:
    return isinstance(value, dict)


def _delete_contract_path(contract: dict[str, Any], path: tuple[str, ...]) -> None:
    current = contract
    for part in path[:-1]:
        child = current[part]
        if not _is_json_object(child):
            raise AssertionError(f"missing contract path: {path}")
        current = child
    del current[path[-1]]


def _schema_property_paths(node: dict[str, Any], path: tuple[str, ...] = ()) -> list[tuple[str, ...]]:
    paths: list[tuple[str, ...]] = []
    properties_value: object = node.get("properties")
    if _is_json_object(properties_value):
        properties = properties_value
        for key, child in properties.items():
            property_path = (*path, "properties", key)
            paths.append(property_path)
            if _is_json_object(child):
                paths.extend(_schema_property_paths(child, property_path))
    definitions_value: object = node.get("$defs")
    if _is_json_object(definitions_value):
        definitions = definitions_value
        for key, definition in definitions.items():
            if _is_json_object(definition):
                paths.extend(_schema_property_paths(definition, (*path, "$defs", key)))
    items_value: object = node.get("items")
    if _is_json_object(items_value):
        items = items_value
        paths.extend(_schema_property_paths(items, (*path, "items")))
    return paths


def _policy_contract_row_mutations() -> tuple[tuple[str, Callable[[dict[str, Any]], None]], ...]:
    source = build_policy_contract_artifact()
    mutations: list[tuple[str, Callable[[dict[str, Any]], None]]] = []
    for index, key in enumerate(source["schema"]["required"]):
        mutations.append(
            (
                f"required row deletion: {key}",
                lambda contract, index=index: contract["schema"]["required"].pop(index),
            )
        )
    for path in _schema_property_paths(source["schema"], ("schema",)):
        mutations.append(
            (
                f"schema property row deletion: {'.'.join(path)}",
                lambda contract, path=path: _delete_contract_path(contract, path),
            )
        )
    for index in range(len(source["invariants"])):
        mutations.append(
            (
                f"invariant row deletion: {index}",
                lambda contract, index=index: contract["invariants"].pop(index),
            )
        )
    return tuple(mutations)


_POLICY_CONTRACT_DRIFT_MUTATIONS = _policy_contract_row_mutations()


@pytest.mark.parametrize(("description", "mutate"), _POLICY_CONTRACT_DRIFT_MUTATIONS)
def test_check_artifact_detects_coherent_policy_contract_artifact_drift(
    tmp_path: Path,
    description: str,
    mutate: Callable[[dict[str, Any]], None],
) -> None:
    policy = load_policy()
    artifact_path = tmp_path / "semantic-types.gen.json"
    brands_path = tmp_path / "semantic-types.gen.ts"
    contract_path = tmp_path / "semantic-types-policy.gen.json"
    digest_path = tmp_path / "semantic-types-policy.gen.sha256"
    artifact_path.write_text(render_artifact(policy), encoding="utf-8")
    brands_path.write_text(render_frontend_brands(policy), encoding="utf-8")
    contract_path.write_text(render_policy_contract_artifact(), encoding="utf-8")
    digest_path.write_text(render_policy_contract_digest(), encoding="utf-8")

    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    mutate(contract)
    mutated_contract = json.dumps(contract)
    contract_path.write_text(mutated_contract, encoding="utf-8")
    digest_path.write_text(f"{hashlib.sha256(mutated_contract.encode()).hexdigest()}\n", encoding="utf-8")

    issues = check_artifact(POLICY_PATH, artifact_path, brands_path, contract_path, digest_path)

    assert issues == [f"SEMTYP005: stale artifact {contract_path}"], description
