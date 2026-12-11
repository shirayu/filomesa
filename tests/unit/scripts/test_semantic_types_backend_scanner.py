import json
from pathlib import Path

from scripts.lint.py.architecture.check_forbidden_usage._main import check_file
from scripts.packages.semantic_types.backend_scanner import (
    check_backend,
    collect_backend_exemption_inventory,
    scan_backend,
)
from scripts.packages.semantic_types.models import BackendAllowedContextKind, NameMatcher, NameMatcherKind
from scripts.packages.semantic_types.policy import load_policy


def test_backend_checker_reports_registered_search_index_text_fields(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "domain"
    package.mkdir(parents=True)
    (package / "sample.py").write_text("snippet: str\n", encoding="utf-8")

    issues = check_backend(tmp_path, load_policy())

    assert len(issues) == 1
    assert 'identifier "snippet" must use SearchIndexText, not str' in issues[0]


def test_media_key_builder_candidates_remain_checked_without_class_exemption(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "domain"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        """
class MediaKeyBuilder:
    def asset(self, user_id: UUID | str, media_asset_id: UUID | str) -> None: ...
""",
        encoding="utf-8",
    )
    policy = load_policy()
    policy.backend_allowed_contexts = [
        context
        for context in policy.backend_allowed_contexts
        if not (context.kind == BackendAllowedContextKind.CLASS and context.exact == "MediaKeyBuilder")
    ]

    issues = check_backend(tmp_path, policy)

    assert len(issues) == 2
    assert all("SEMTYP002" in issue for issue in issues)
    assert any('identifier "user_id" must use UserId' in issue for issue in issues)
    assert any('identifier "media_asset_id" must use MediaAssetId' in issue for issue in issues)


def test_backend_checker_enforces_duration_seconds_boundaries(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "usecase"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        """
from filomesa.domain.value_objects.identifiers import DurationSeconds

def invalid_timeout(timeout_seconds: int) -> None: ...
def invalid_abort_timeout(abort_persist_timeout_seconds: float) -> None: ...
def valid(timeout_seconds: DurationSeconds) -> None: ...
""",
        encoding="utf-8",
    )

    issues = check_backend(tmp_path, load_policy())

    assert len(issues) == 2
    assert 'identifier "timeout_seconds" must use DurationSeconds, not int' in issues[0]
    assert 'identifier "abort_persist_timeout_seconds" must use DurationSeconds, not float' in issues[1]


def test_backend_checker_enforces_test_stub_repository_boundary_types(tmp_path: Path) -> None:
    package = tmp_path / "tests" / "unit" / "stubs"
    package.mkdir(parents=True)
    (package / "chat_session_repositories.py").write_text(
        "async def update_session_for_user(expected_revision: int) -> None: ...\n",
        encoding="utf-8",
    )

    issues = check_backend(tmp_path, load_policy())

    assert len(issues) == 1
    assert issues[0].startswith("tests/unit/stubs/chat_session_repositories.py:1:1: SEMTYP001")
    assert 'identifier "expected_revision" must use SessionRevision, not int' in issues[0]


def test_backend_checker_enforces_test_support_modules(tmp_path: Path) -> None:
    package = tmp_path / "tests" / "unit"
    package.mkdir(parents=True)
    (package / "helpers.py").write_text("def helper(session_id: str) -> None: ...\n", encoding="utf-8")

    issues = check_backend(tmp_path, load_policy())

    assert len(issues) == 1
    assert issues[0].startswith("tests/unit/helpers.py:1:1: SEMTYP001")
    assert 'identifier "session_id" must use SessionId, not str' in issues[0]


def test_backend_checker_skips_test_case_module_declarations(tmp_path: Path) -> None:
    package = tmp_path / "tests" / "unit"
    package.mkdir(parents=True)
    (package / "test_sample.py").write_text(
        """
def test_uses_plain_fixture_value(sample_user_id: str) -> None:
    session_id: str = "session"
""",
        encoding="utf-8",
    )

    assert check_backend(tmp_path, load_policy()) == []


def test_backend_checker_ignores_exemption_text_inside_string_literals(tmp_path: Path) -> None:
    package = tmp_path / "tests" / "unit"
    package.mkdir(parents=True)
    (package / "helpers.py").write_text(
        """
def helper() -> str:
    return "# lint: primitive-type-exempt - TODO"
""",
        encoding="utf-8",
    )

    assert check_backend(tmp_path, load_policy()) == []


def test_backend_scanner_classifies_excluded_name_matchers_from_policy(tmp_path: Path) -> None:
    package = tmp_path / "package"
    package.mkdir()
    (package / "sample.py").write_text("vendor_id: str\n", encoding="utf-8")
    policy = load_policy().model_copy(
        update={"excluded_name_matchers": [NameMatcher(kind=NameMatcherKind.PARTIAL_MATCH, value="vendor")]}
    )

    candidates = scan_backend(package, policy)

    assert candidates[0]["classification"] == "external"


def test_backend_checker_enforces_registered_identifier_even_when_name_contains_excluded_token(
    tmp_path: Path,
) -> None:
    package = tmp_path / "filomesa" / "domain"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        "provider_id: str\nwire_model_id: str\n",
        encoding="utf-8",
    )

    issues = check_backend(tmp_path, load_policy())

    assert len(issues) == 2
    assert 'identifier "provider_id" must use ProviderId, not str' in issues[0]
    assert 'identifier "wire_model_id" must use WireModelId, not str' in issues[1]


def test_backend_scanner_classifies_matcher_only_registered_name_as_domain(tmp_path: Path) -> None:
    package = tmp_path / "package"
    package.mkdir()
    (package / "sample.py").write_text("upload_size_bytes: int\n", encoding="utf-8")

    candidates = scan_backend(package, load_policy())

    assert candidates[0]["classification"] == "domain"


def test_backend_checker_does_not_force_frontend_only_type_on_backend_declaration(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "infrastructure"
    package.mkdir(parents=True)
    (package / "sample.py").write_text("session_client_id: str\n", encoding="utf-8")

    issues = check_backend(tmp_path, load_policy())

    assert len(issues) == 1
    assert "ClientAttachmentId" not in issues[0]
    assert 'SEMTYP001 unknown primitive identifier "session_client_id"' in issues[0]


def test_backend_scanner_skips_annotated_type_aliases(tmp_path: Path) -> None:
    package = tmp_path / "package"
    package.mkdir()
    (package / "sample.py").write_text(
        "from typing import Annotated\nfrom pydantic import Field\nExecutionId = Annotated[str, Field(min_length=1)]\n",
        encoding="utf-8",
    )

    assert scan_backend(package, load_policy()) == []


def test_backend_scanner_collects_exemption_inventory_metadata(tmp_path: Path) -> None:
    package = tmp_path / "package"
    package.mkdir()
    (package / "sample.py").write_text(
        "# lint: primitive-type-exempt - wire identifier\nupload_id: str\n",
        encoding="utf-8",
    )

    assert collect_backend_exemption_inventory(package, load_policy()) == [
        {
            "classification": "transport",
            "declaration_kind": "variable",
            "file": "sample.py",
            "language": "python",
            "line": 1,
            "module": ".",
            "name": "upload_id",
            "reason": "wire identifier",
            "reason_valid": True,
            "resolved_type": "str",
        }
    ]


def test_backend_inventory_keeps_invalid_exemption_reasons(tmp_path: Path) -> None:
    package = tmp_path / "package"
    package.mkdir()
    (package / "sample.py").write_text(
        "# lint: primitive-type-exempt - TODO\nupload_id: str\n",
        encoding="utf-8",
    )

    assert collect_backend_exemption_inventory(package, load_policy())[0] == {
        "classification": "transport",
        "declaration_kind": "variable",
        "file": "sample.py",
        "language": "python",
        "line": 1,
        "module": ".",
        "name": "upload_id",
        "reason": "TODO",
        "reason_valid": False,
        "resolved_type": "str",
    }


def test_backend_checker_matches_only_configured_fastapi_route_parameters(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "presentation"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        """
class Router:
    def get(self, path: str):
        return lambda function: function

router = Router()

@router.get("/users/{user_id}")
def endpoint(user_id: str, tenant_id: str) -> None:
    user_id: str = "shadowed"

def ordinary(user_id: str) -> None: ...
""",
        encoding="utf-8",
    )

    issues = check_backend(tmp_path, load_policy(), validate_context_usage=True)

    assert len(issues) == 4
    assert sum('identifier "tenant_id"' in issue for issue in issues) == 1
    assert sum('identifier "user_id"' in issue for issue in issues) == 3
    assert not any("unused backend context" in issue for issue in issues)


def test_backend_checker_rejects_unused_structured_context(tmp_path: Path) -> None:
    package = tmp_path / "filomesa"
    package.mkdir()
    (package / "sample.py").write_text("value = 1\n", encoding="utf-8")

    raw = json.loads(Path("config/policy/semantic-types.json").read_text(encoding="utf-8"))
    raw["backend_structured_contexts"] = [{"kind": "fastapi_route_parameter", "names": ["user_id", "workflow_id"]}]
    policy_path = tmp_path / "policy.json"
    policy_path.write_text(json.dumps(raw), encoding="utf-8")

    issues = check_backend(tmp_path, load_policy(policy_path), validate_context_usage=True)

    assert any(
        "SEMTYP005 unused backend context fastapi_route_parameter:user_id,workflow_id" in issue for issue in issues
    )


def test_backend_checker_exact_function_context_does_not_match_similar_name(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "domain"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        """
def normalize_part_ids(upload_id: str) -> None: ...
def normalize_part_ids_extra(upload_id: str) -> None: ...
""",
        encoding="utf-8",
    )

    issues = check_backend(tmp_path, load_policy())

    assert len(issues) == 1
    assert 'identifier "upload_id"' in issues[0]


def test_backend_checker_handles_protocol_alias_union_and_uuid_alias(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "domain"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        """
from typing import Protocol as Interface
from uuid import UUID as UuidType
from filomesa.domain.value_objects.identifiers import SessionId as ChatSessionId

class Sessions(Interface):
    def valid(self, session_id: ChatSessionId | None) -> None: ...
    def invalid(self, session_id: UuidType | None) -> None: ...
""",
        encoding="utf-8",
    )

    issues = check_backend(tmp_path, load_policy())

    assert len(issues) == 1
    assert "SEMTYP002" in issues[0]
    assert 'identifier "session_id" must use SessionId' in issues[0]


def test_backend_checker_enforces_registered_existing_identifier_families(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "domain"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        """
def invalid(
    execution_id: str,
    event_id: str,
    part_id: str,
    preset_id: str,
    refresh_session_id: str,
    token_family_id: str,
    parent_chat_message_id: str,
    continuation_source_message_id: str,
    edited_source_message_id: str,
    regenerating_source_message_id: str,
    assistant_message_id: str,
    from_part_id: str,
    to_part_id: str,
    workflow_id: str,
) -> None: ...
""",
        encoding="utf-8",
    )

    issues = check_backend(tmp_path, load_policy())

    assert len(issues) == 14
    assert all("SEMTYP002" in issue for issue in issues)


def test_backend_checker_owns_pydantic_id_rule_and_exemptions(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "presentation"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        """
import pydantic as pd
from uuid import UUID as UuidType

class Bad(pd.BaseModel):
    id: UuidType

# lint: primitive-type-exempt - external wire identifier
external_id: str

# lint: primitive-type-exempt -
unused: str
""",
        encoding="utf-8",
    )

    issues = check_backend(tmp_path, load_policy())

    assert any("SEMTYP001" in issue for issue in issues)
    assert any("SEMTYP004" in issue and "placeholder term" in issue for issue in issues)


def test_backend_checker_limits_pydantic_id_rule_to_model_fields(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "presentation"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        """
from pydantic import BaseModel

class Parent(BaseModel):
    value: str

class Child(Parent):
    id: str

    def resolve(self, id: str) -> str:
        id: str = "local"
        return id

id: str
""",
        encoding="utf-8",
    )

    issues = check_backend(tmp_path, load_policy())

    assert len(issues) == 1
    assert 'Pydantic field "id" must use a semantic identifier type' in issues[0]


def test_backend_checker_rejects_placeholder_exemption_reason(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "domain"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        "# lint: primitive-type-exempt - TODO migrate later\nupload_id: str\n",
        encoding="utf-8",
    )

    issues = check_backend(tmp_path, load_policy())

    assert any("SEMTYP001" in issue for issue in issues)
    assert any("SEMTYP004" in issue and "placeholder term" in issue for issue in issues)


def test_backend_checker_accepts_exemption_for_inferred_assignment(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "domain"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        "# lint: primitive-type-exempt - transport boundary representation\nupload_id = make_upload_id()\n",
        encoding="utf-8",
    )

    assert check_backend(tmp_path, load_policy()) == []


def test_backend_checker_rejects_exemption_for_nonprimitive_type(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "domain"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        "# lint: primitive-type-exempt - unnecessary typed identifier exemption\npart_id: PartId\n",
        encoding="utf-8",
    )

    issues = check_backend(tmp_path, load_policy())

    assert len(issues) == 1
    assert "SEMTYP004 unused or misplaced semantic identifier exemption" in issues[0]


def test_backend_checker_rejects_unknown_candidate_in_all_layers(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "infrastructure"
    package.mkdir(parents=True)
    (package / "sample.py").write_text("tenant_id: str\n", encoding="utf-8")

    issues = check_backend(tmp_path, load_policy())

    assert len(issues) == 1
    assert 'SEMTYP001 unknown primitive identifier "tenant_id"' in issues[0]


def test_backend_checker_rejects_wrong_known_type_outside_migrated_layers(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "presentation"
    package.mkdir(parents=True)
    (package / "sample.py").write_text("session_id: str\n", encoding="utf-8")

    issues = check_backend(tmp_path, load_policy())

    assert len(issues) == 1
    assert 'SEMTYP001 identifier "session_id" must use SessionId, not str' in issues[0]


def test_check_backend_is_unaffected_when_collector_is_not_supplied(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "presentation"
    package.mkdir(parents=True)
    (package / "sample.py").write_text("session_id: str\n", encoding="utf-8")

    issues = check_backend(tmp_path, load_policy())

    assert len(issues) == 1
    assert 'identifier "session_id" must use SessionId, not str' in issues[0]


def test_pydantic_id_violation_has_only_semantic_type_owner(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "presentation"
    package.mkdir(parents=True)
    source = package / "sample.py"
    source.write_text(
        """
from pydantic import BaseModel

class Bad(BaseModel):
    id: str
""",
        encoding="utf-8",
    )

    semantic_issues = check_backend(tmp_path, load_policy())
    forbidden_issues = check_file(source)

    assert len([issue for issue in semantic_issues if "SEMTYP001" in issue]) == 1
    assert forbidden_issues == []
