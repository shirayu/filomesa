import json
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.packages.semantic_types.policy import (
    POLICY_PATH,
    build_artifact,
    build_policy_contract_artifact,
    check_artifact,
    load_policy,
    render_artifact,
    render_frontend_brands,
    render_policy_contract_artifact,
    render_policy_contract_digest,
)
from scripts.packages.task_contracts.taskfile_includes import load_flattened_tasks

_SCANNED_DIRS = (Path("filomesa"), Path("frontend/src"))
_SCANNED_SUFFIXES = (".py", ".ts", ".tsx", ".json")


@lru_cache(maxsize=1)
def _codebase_text() -> str:
    chunks: list[str] = []
    for root in _SCANNED_DIRS:
        for path in root.rglob("*"):
            if path.suffix in _SCANNED_SUFFIXES and path.is_file():
                chunks.append(path.read_text(encoding="utf-8"))
    return "\n".join(chunks)


def test_policy_matches_python_identifier_contract() -> None:
    artifact = build_artifact(load_policy())

    assert artifact["schema_version"] == 1
    assert [item["typescript_type"] for item in artifact["frontend_brands"]] == [
        "SessionId",
        "ActionId",
        "RequestCorrelationId",
        "ErrorId",
        "ChatNotificationScopeId",
        "MessageId",
        "UserId",
        "ApiKeyId",
        "WorkflowId",
        "ProviderId",
        "WireModelId",
        "PartId",
        "TextAttachmentFilename",
        "MediaAssetId",
        "OperationId",
        "AuditLogId",
        "ScanRunId",
        "ExportJobId",
        "OrphanCandidateId",
        "WorkflowRunId",
        "WorkflowStepId",
        "WorkflowInteractionId",
        "WorkflowPresetId",
        "ModelAnnotationKey",
        "ModelMatchKey",
        "ModelLabelId",
        "ModelLabelGroupId",
        "AuthSessionId",
        "ByteSize",
        "DurationSeconds",
        "TokenCount",
        "SessionRevision",
        "SettlementGeneration",
        "DurationMilliseconds",
        "AuthSessionGeneration",
        "ReconciliationEpisodeGeneration",
        "CrossTabEventId",
        "CrossTabSourceId",
        "GenerationEpisodeId",
        "RefreshLeaseHolderId",
        "CookieName",
        "CookieValue",
        "ClientAttachmentId",
        "TextAttachmentIdentity",
        "ImagePartIdentity",
        "AudioPartIdentity",
        "ChatBoundaryKey",
        "SaveSequence",
    ]
    assert len(artifact["policy_sha256"]) == 64


def test_render_frontend_brands_generates_uuid_and_integer_parse_trusted_functions() -> None:
    policy = load_policy()

    rendered = render_frontend_brands(policy)

    for name in [
        "SessionId",
        "MessageId",
        "UserId",
        "ApiKeyId",
        "WorkflowId",
        "PartId",
        "MediaAssetId",
        "OperationId",
        "AuditLogId",
        "ScanRunId",
    ]:
        assert f"export const trusted{name} = (value: ValidatedUuid): {name} => value as unknown as {name};" in rendered
        assert (
            f'export const parse{name} = (value: string): {name} => trusted{name}(validateUuid(value, "{name}"));'
            in rendered
        )
    assert "export const trustedByteSize = (value: number): ByteSize => value as unknown as ByteSize;" in rendered
    assert "export const parseByteSize = (value: number): ByteSize => {" in rendered
    assert (
        "export const trustedDurationMilliseconds = (value: number): DurationMilliseconds => "
        "value as unknown as DurationMilliseconds;"
    ) in rendered
    assert "export const parseDurationMilliseconds = (value: number): DurationMilliseconds => {" in rendered
    assert (
        "export const trustedAuthSessionGeneration = (value: number): AuthSessionGeneration => "
        "value as unknown as AuthSessionGeneration;"
    ) in rendered
    assert "export const parseAuthSessionGeneration = (value: number): AuthSessionGeneration => {" in rendered
    assert (
        "export const trustedSaveSequence = (value: number): SaveSequence => value as unknown as SaveSequence;"
        in rendered
    )
    assert "export const parseSaveSequence = (value: number): SaveSequence => {" in rendered
    assert "if (!Number.isInteger(value) || value < 0) {" in rendered
    assert (
        "export const trustedWorkflowPresetId = (value: string): WorkflowPresetId => "
        "value as unknown as WorkflowPresetId;"
    ) in rendered
    assert "export const trustedCookieName = (value: string): CookieName => value as unknown as CookieName;" in rendered
    assert (
        "export const trustedClientAttachmentId = (value: string): ClientAttachmentId => "
        "value as unknown as ClientAttachmentId;"
    ) in rendered
    assert "export const parseWorkflowPresetId = (value: string): WorkflowPresetId => {" in rendered
    assert r"if (!/^[a-z0-9_-]+\/[a-z0-9_-]+$/.test(value)) {" in rendered
    assert "export const parseCookieValue = (value: string): CookieValue => {" in rendered
    assert "if (!/.+/.test(value)) {" in rendered
    assert "export const parseChatBoundaryKey = (value: string): ChatBoundaryKey => {" in rendered
    assert "if (!/^chat-boundary:.+/.test(value)) {" in rendered
    assert 'import { validate as isUuid } from "uuid";' in rendered
    assert "export class InvalidByteSizeError extends Error {" in rendered
    assert "export class InvalidWorkflowPresetIdError extends Error {" in rendered
    assert "throw new InvalidByteSizeError();" in rendered
    assert "throw new InvalidWorkflowPresetIdError();" in rendered
    assert 'throw new Error("Invalid ByteSize");' not in rendered


def test_render_frontend_brands_uses_dedicated_error_class_for_every_brand() -> None:
    # Guards against a brand regressing to a generic `Error` (as ByteSize once did): every
    # generated brand must raise its own dedicated error class, uuid or integer alike.
    policy = load_policy()

    rendered = render_frontend_brands(policy)

    for brand in build_artifact(policy)["frontend_brands"]:
        name = brand["typescript_type"]
        if brand["runtime"] == "uuid":
            assert "throw new InvalidSemanticIdentifierError(" in rendered
        else:
            assert f"export class Invalid{name}Error extends Error {{" in rendered
            assert f"throw new Invalid{name}Error();" in rendered


def test_render_frontend_brands_omits_uuid_helpers_when_no_uuid_brand_is_registered() -> None:
    policy = load_policy()
    byte_size_only = [item for item in policy.identifiers if item.category == "byte_size"]
    policy = policy.model_copy(update={"identifiers": byte_size_only})

    rendered = render_frontend_brands(policy)

    assert "ValidatedUuid" not in rendered
    assert "validateUuid" not in rendered
    assert "InvalidSemanticIdentifierError" not in rendered
    assert 'import { validate as isUuid } from "uuid";' not in rendered
    assert "export const parseByteSize" in rendered


def test_policy_contract_artifact_is_derived_from_pydantic_schema_and_invariants() -> None:
    artifact = build_policy_contract_artifact()

    assert artifact["artifact_version"] == 1
    assert artifact["source_model"].endswith("SemanticTypesPolicy")
    assert artifact["schema"]["title"] == "SemanticTypesPolicy"
    assert set(artifact["schema"]["required"]) == {
        "schema_version",
        "diagnostic_codes",
        "identifiers",
        "allowed_categories",
        "backend_allowed_contexts",
        "backend_structured_contexts",
        "exemption_reasons",
        "frontend_exemption_budget",
    }
    assert artifact["invariants"] == [
        {"kind": "unique_values", "path": "identifiers", "property": "category"},
        {"kind": "unique_nested_values", "path": "identifiers", "property": "names"},
        {
            "kind": "exact_keys",
            "path": "diagnostic_codes",
            "values": [
                "SEMTYP001",
                "SEMTYP002",
                "SEMTYP003",
                "SEMTYP004",
                "SEMTYP005",
                "SEMTYP006",
                "SEMTYP007",
                "SEMTYP011",
                "SEMTYP012",
            ],
        },
        {
            "kind": "unique_composite_values",
            "path": "backend_structured_contexts",
            "properties": ["kind", "names"],
        },
        {"kind": "unique_nested_values", "path": "backend_structured_contexts", "property": "names"},
        {
            "kind": "unique_normalized_values",
            "path": "exemption_reasons.forbidden_terms",
            "normalization": "trim_lower",
        },
        {"kind": "unique_values_per_item", "path": "identifiers", "property": "enforcement_scope"},
        {"kind": "forbid_uppercase_nested_values", "path": "identifiers", "property": "names"},
        {"kind": "non_blank_nested_values", "path": "identifiers", "property": "decision_notes"},
        {"kind": "minimum_mapping_values", "path": "frontend_exemption_budget.by_reason", "minimum": 0},
        {
            "kind": "requires_contains",
            "path": "identifiers",
            "when": {"property": "generate_frontend_brand", "equals": True},
            "property": "enforcement_scope",
            "value": "frontend",
        },
        {
            "kind": "requires_contains",
            "path": "identifiers",
            "when": {"property": "frontend_enforcement", "equals": "always"},
            "property": "enforcement_scope",
            "value": "frontend",
        },
        {
            "kind": "relation_references",
            "paths": ["forbidden_frontend_casts", "forbidden_frontend_comparisons"],
            "properties": ["from_type", "to_type"],
            "values_path": "identifiers",
            "values_property": "typescript_type",
            "values_when": {"property": "generate_frontend_brand", "equals": True},
            "values_contains": {"property": "enforcement_scope", "value": "frontend"},
        },
    ]


def _policy_invariant_mutations() -> list[tuple[str, Callable[[dict[str, Any]], None]]]:
    return [
        ("duplicate categories", lambda raw: raw["identifiers"][1].__setitem__("category", "session")),
        ("duplicate names", lambda raw: raw["identifiers"][1].__setitem__("names", ["session_id"])),
        ("missing diagnostic code", lambda raw: raw["diagnostic_codes"].pop("SEMTYP001")),
        (
            "duplicate structured context",
            lambda raw: raw.__setitem__(
                "backend_structured_contexts",
                [
                    {"kind": "fastapi_route_parameter", "names": ["user_id"]},
                    {"kind": "fastapi_route_parameter", "names": ["user_id"]},
                ],
            ),
        ),
        (
            "duplicate structured context names",
            lambda raw: raw.__setitem__(
                "backend_structured_contexts",
                [{"kind": "fastapi_route_parameter", "names": ["user_id", "user_id"]}],
            ),
        ),
        (
            "duplicate normalized forbidden term",
            lambda raw: raw["exemption_reasons"]["forbidden_terms"].append(" TODO "),
        ),
        (
            "duplicate enforcement scope",
            lambda raw: raw["identifiers"][0].__setitem__("enforcement_scope", ["frontend", "frontend"]),
        ),
        ("uppercase name", lambda raw: raw["identifiers"][0].__setitem__("names", ["Session_Id"])),
        ("blank decision note", lambda raw: raw["identifiers"][0].__setitem__("decision_notes", [" "])),
        (
            "negative exemption budget",
            lambda raw: raw["frontend_exemption_budget"]["by_reason"].__setitem__("invalid", -1),
        ),
        (
            "frontend brand without frontend scope",
            lambda raw: raw["identifiers"][0].__setitem__("enforcement_scope", ["backend"]),
        ),
        (
            "always enforcement without frontend scope",
            lambda raw: raw["identifiers"][1].update(
                {"frontend_enforcement": "always", "enforcement_scope": ["backend"]}
            ),
        ),
        (
            "unknown frontend relation type",
            lambda raw: raw["forbidden_frontend_casts"][0].__setitem__("to_type", "UnknownBrand"),
        ),
    ]


@pytest.mark.parametrize(("description", "mutate"), _policy_invariant_mutations())
def test_pydantic_policy_invariant_mutations_are_rejected(
    tmp_path: Path,
    description: str,
    mutate: Callable[[dict[str, Any]], None],
) -> None:
    raw = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
    mutate(raw)
    path = tmp_path / f"{description.replace(' ', '_')}.json"
    path.write_text(json.dumps(raw), encoding="utf-8")

    with pytest.raises(ValueError):
        load_policy(path)


def test_check_artifact_detects_stale_frontend_brands_after_policy_change(tmp_path: Path) -> None:
    raw = json.loads(Path("config/policy/semantic-types.json").read_text(encoding="utf-8"))
    policy_path = tmp_path / "policy.json"
    policy_path.write_text(json.dumps(raw), encoding="utf-8")
    artifact_path = tmp_path / "semantic-types.gen.json"
    brands_path = tmp_path / "semantic-types.gen.ts"
    contract_path = tmp_path / "semantic-types-policy.gen.json"
    original_policy = load_policy(policy_path)
    artifact_path.write_text(render_artifact(original_policy), encoding="utf-8")
    brands_path.write_text(render_frontend_brands(original_policy), encoding="utf-8")
    contract_path.write_text(render_policy_contract_artifact(), encoding="utf-8")
    digest_path = tmp_path / "semantic-types-policy.gen.sha256"
    digest_path.write_text(render_policy_contract_digest(), encoding="utf-8")

    assert check_artifact(policy_path, artifact_path, brands_path, contract_path, digest_path) == []

    # Simulate forgetting to regenerate semantic-types.gen.ts after a policy change:
    # the JSON artifact is refreshed but the frontend brands file is left stale.
    raw["identifiers"][0]["names"].append("brand_new_alias_id")
    policy_path.write_text(json.dumps(raw), encoding="utf-8")
    updated_policy = load_policy(policy_path)
    artifact_path.write_text(render_artifact(updated_policy), encoding="utf-8")

    issues = check_artifact(policy_path, artifact_path, brands_path, contract_path, digest_path)

    assert any("stale artifact" in issue and str(brands_path) in issue for issue in issues)


def test_check_artifact_ignores_formatting_drift_in_frontend_brands(tmp_path: Path) -> None:
    policy = load_policy()
    artifact_path = tmp_path / "semantic-types.gen.json"
    brands_path = tmp_path / "semantic-types.gen.ts"
    artifact_path.write_text(render_artifact(policy), encoding="utf-8")
    rendered = render_frontend_brands(policy)
    reformatted = rendered.replace(
        "export const parseMediaAssetId = (value: string): MediaAssetId => "
        'trustedMediaAssetId(validateUuid(value, "MediaAssetId"));',
        "export const parseMediaAssetId = (value: string): MediaAssetId =>\n"
        '  trustedMediaAssetId(validateUuid(value, "MediaAssetId"));',
    )
    assert reformatted != rendered
    brands_path.write_text(reformatted, encoding="utf-8")

    contract_path = tmp_path / "semantic-types-policy.gen.json"
    contract_path.write_text(render_policy_contract_artifact(), encoding="utf-8")
    digest_path = tmp_path / "semantic-types-policy.gen.sha256"
    digest_path.write_text(render_policy_contract_digest(), encoding="utf-8")

    assert check_artifact(POLICY_PATH, artifact_path, brands_path, contract_path, digest_path) == []


def test_check_artifact_detects_policy_contract_digest_drift(tmp_path: Path) -> None:
    policy = load_policy()
    artifact_path = tmp_path / "semantic-types.gen.json"
    brands_path = tmp_path / "semantic-types.gen.ts"
    contract_path = tmp_path / "semantic-types-policy.gen.json"
    digest_path = tmp_path / "semantic-types-policy.gen.sha256"
    artifact_path.write_text(render_artifact(policy), encoding="utf-8")
    brands_path.write_text(render_frontend_brands(policy), encoding="utf-8")
    contract_path.write_text(render_policy_contract_artifact(), encoding="utf-8")
    digest_path.write_text("0" * 64 + "\n", encoding="utf-8")

    issues = check_artifact(POLICY_PATH, artifact_path, brands_path, contract_path, digest_path)

    assert issues == [f"SEMTYP005: stale artifact {digest_path}"]


def test_every_registered_name_appears_in_the_codebase() -> None:
    # Guards against dead `names` entries (config-only identifiers with no real usage in
    # filomesa/ or frontend/src/) as found for the byte_size category during the
    # semantic-types naming cleanup. `matchers` are not covered here: suffix/partial_match
    # patterns match too broad a set of names to verify by simple presence.
    policy = load_policy()
    text = _codebase_text()

    def frontend_spelling(name: str) -> str:
        head, *tail = name.split("_")
        return head + "".join(part.capitalize() for part in tail)

    def has_codebase_usage(item_type: str, name: str) -> bool:
        if name in text or frontend_spelling(name) in text:
            return True
        # Frontend-only generated brands are bootstrapped before their production call sites
        # migrate, so the generated brand itself is enough to prove the contract is available.
        return item_type in text

    dead_names = [
        f"{item.category}: {name}"
        for item in policy.identifiers
        for name in item.names
        if not has_codebase_usage(item.typescript_type, name)
    ]

    assert dead_names == []


def test_semantic_type_quality_gates_are_connected_once() -> None:
    lint_tasks = load_flattened_tasks(Path("taskfiles/Taskfile.lint.yml"))
    root_tasks = yaml.safe_load(Path("Taskfile.yml").read_text(encoding="utf-8"))["tasks"]

    all_dependencies = lint_tasks["all"]["deps"]
    assert all_dependencies.count("contracts:semantic-type-policy") == 1
    assert all_dependencies.count("contracts:semantic-types") == 1
    assert "contracts:semantic-types:backend" not in all_dependencies
    assert "contracts:semantic-types:frontend" not in all_dependencies

    semantic_dependencies = lint_tasks["contracts:semantic-types"]["deps"]
    assert semantic_dependencies == [
        "contracts:semantic-types:backend",
        "contracts:semantic-types:frontend",
        "contracts:semantic-types:scripts",
    ]
    assert "contracts:semantic-types:update" not in lint_tasks
    assert root_tasks["lint"]["cmds"] == [{"task": "lint:all"}]
