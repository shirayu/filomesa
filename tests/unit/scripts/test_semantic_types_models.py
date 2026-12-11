import json
from pathlib import Path

import pytest
from pydantic import BaseModel, ConfigDict

from scripts.packages.semantic_types.models import (
    EnforcementTarget,
    FrontendEnforcementMode,
    IdentifierPolicy,
    NameMatcher,
    NameMatcherKind,
)
from scripts.packages.semantic_types.policy import load_policy


class _MatcherNameCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    matches: bool


class _MatcherCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str
    matcher: NameMatcher
    names: list[_MatcherNameCase]


def _load_shared_matcher_cases() -> list[_MatcherCase]:
    fixture = json.loads(Path("tests/fixtures/semantic_types/name_matcher_cases.json").read_text(encoding="utf-8"))
    return [_MatcherCase.model_validate(item) for item in fixture["cases"]]


def _identifier_policy(**overrides: object) -> IdentifierPolicy:
    payload: dict[str, object] = {
        "category": "widget",
        "names": ["widget_id"],
        "matchers": [],
        "python_type": "WidgetId",
        "typescript_type": "WidgetId",
        "runtime": "string",
        "owner": "test",
        "parser": "test",
        "boundaries": ["api"],
        "generate_frontend_brand": False,
    }
    payload.update(overrides)
    return IdentifierPolicy.model_validate(payload)


def test_name_matcher_matches_shared_cross_runtime_fixture() -> None:
    for item in _load_shared_matcher_cases():
        for name_case in item.names:
            assert item.matcher.matches(name_case.name) is name_case.matches, item.description


def test_name_matcher_exact_match_requires_full_equality() -> None:
    matcher = NameMatcher(kind=NameMatcherKind.EXACT_MATCH, value="id")

    assert matcher.matches("id")
    assert not matcher.matches("user_id")
    assert not matcher.matches("Id")


def test_name_matcher_partial_match_is_case_insensitive_substring() -> None:
    matcher = NameMatcher(kind=NameMatcherKind.PARTIAL_MATCH, value="file_size")

    assert matcher.matches("total_file_size_variant")
    assert matcher.matches("FILE_SIZE")
    assert not matcher.matches("filesize")


def test_name_matcher_suffix_respects_require_longer_than() -> None:
    matcher = NameMatcher(kind=NameMatcherKind.SUFFIX, value="Id", require_longer_than=2)

    assert matcher.matches("fooId")
    assert not matcher.matches("Id")


def test_name_matcher_prefix_respects_require_longer_than() -> None:
    matcher = NameMatcher(kind=NameMatcherKind.PREFIX, value="raw_", require_longer_than=4)

    assert matcher.matches("raw_payload")
    assert not matcher.matches("raw_")


def test_identifier_policy_matches_name_via_names_or_matchers() -> None:
    policy_item = _identifier_policy(matchers=[NameMatcher(kind=NameMatcherKind.SUFFIX, value="_widget_count")])

    assert policy_item.matches_name("widget_id")
    assert policy_item.matches_name("active_widget_count")
    assert not policy_item.matches_name("gadget_id")


def test_identifier_policy_rejects_malformed_contract_identifiers() -> None:
    with pytest.raises(ValueError):
        _identifier_policy(category="Widget")

    with pytest.raises(ValueError):
        _identifier_policy(python_type="widget_id")


def test_identifier_policy_defaults_to_backend_and_frontend_scope() -> None:
    policy_item = _identifier_policy(generate_frontend_brand=True)

    assert policy_item.enforcement_scope == [EnforcementTarget.BACKEND, EnforcementTarget.FRONTEND]
    assert policy_item.applies_to_backend
    assert policy_item.applies_to_frontend
    assert policy_item.frontend_enforcement == FrontendEnforcementMode.MIGRATED_ONLY


def test_frontend_only_policy_does_not_make_backend_candidate_names(tmp_path: Path) -> None:
    raw = json.loads(Path("config/policy/semantic-types.json").read_text(encoding="utf-8"))
    raw["identifiers"].append(
        {
            "category": "browser_only",
            "names": ["browser_only_value"],
            "python_type": "BrowserOnlyValue",
            "typescript_type": "BrowserOnlyValue",
            "runtime": "string",
            "owner": "frontend",
            "parser": "frontend only",
            "boundaries": ["browser"],
            "generate_frontend_brand": True,
            "enforcement_scope": ["frontend"],
            "frontend_enforcement": "always",
        }
    )
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(raw), encoding="utf-8")

    policy = load_policy(path)

    assert not policy.is_candidate_name("browser_only_value")


def test_policy_is_candidate_name_driven_entirely_by_config(tmp_path: Path) -> None:
    """Adding a name to an identifier's `names` list is sufficient to make it a candidate,
    without any change to the Python matching code (config drives the check, not hardcoding)."""
    base_policy = load_policy()
    assert not base_policy.is_candidate_name("totally_custom_field")

    raw = json.loads(Path("config/policy/semantic-types.json").read_text(encoding="utf-8"))
    for item in raw["identifiers"]:
        if item["category"] == "search_index_text":
            item["names"].append("totally_custom_field")
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(raw), encoding="utf-8")

    updated_policy = load_policy(path)

    assert updated_policy.is_candidate_name("totally_custom_field")


def test_policy_unregistered_id_matchers_flag_unknown_id_style_fields() -> None:
    policy = load_policy()

    assert policy.is_candidate_name("brand_new_id")
    assert not policy.is_candidate_name("brand_new_field")


def test_policy_rejects_unknown_fields(tmp_path: Path) -> None:
    raw = json.loads(Path("config/policy/semantic-types.json").read_text(encoding="utf-8"))
    raw["unknown"] = True
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(raw), encoding="utf-8")

    try:
        load_policy(path)
    except ValueError:
        pass
    else:
        raise AssertionError("unknown policy fields must be rejected")


def test_policy_rejects_unknown_allowed_category(tmp_path: Path) -> None:
    raw = json.loads(Path("config/policy/semantic-types.json").read_text(encoding="utf-8"))
    raw["allowed_categories"].append("temporary")
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(raw), encoding="utf-8")

    with pytest.raises(ValueError):
        load_policy(path)


def test_policy_rejects_malformed_forbidden_relation_diagnostic_code(tmp_path: Path) -> None:
    raw = json.loads(Path("config/policy/semantic-types.json").read_text(encoding="utf-8"))
    raw["forbidden_frontend_casts"][0]["diagnostic_code"] = "semantic-type-9"
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(raw), encoding="utf-8")

    with pytest.raises(ValueError):
        load_policy(path)


def test_policy_rejects_camel_case_names() -> None:
    # names records only the backend snake_case spelling; the frontend scanner derives the
    # camelCase form via toSnakeCase normalization, so a literal camelCase entry is redundant
    # and must be rejected rather than silently accepted alongside its snake_case sibling.
    try:
        _identifier_policy(names=["widget_id", "widgetId"])
    except ValueError:
        pass
    else:
        raise AssertionError("camelCase names must be rejected")


def test_identifier_policy_accepts_non_empty_decision_notes() -> None:
    policy = _identifier_policy(decision_notes=["frontend brand is omitted because this value is backend-only"])

    assert policy.decision_notes == ["frontend brand is omitted because this value is backend-only"]


def test_identifier_policy_rejects_empty_decision_notes() -> None:
    try:
        _identifier_policy(decision_notes=[""])
    except ValueError:
        pass
    else:
        raise AssertionError("empty decision notes must be rejected")


def test_policy_rejects_duplicate_names_within_a_category(tmp_path: Path) -> None:
    raw = json.loads(Path("config/policy/semantic-types.json").read_text(encoding="utf-8"))
    raw["identifiers"][0]["names"].append(raw["identifiers"][0]["names"][0])
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(raw), encoding="utf-8")

    try:
        load_policy(path)
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate names within a category must be rejected")


def test_policy_rejects_duplicate_structured_contexts(tmp_path: Path) -> None:
    raw = json.loads(Path("config/policy/semantic-types.json").read_text(encoding="utf-8"))
    context = {"kind": "fastapi_route_parameter", "names": ["user_id"]}
    raw["backend_structured_contexts"] = [context, context]
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(raw), encoding="utf-8")

    try:
        load_policy(path)
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate structured contexts must be rejected")
