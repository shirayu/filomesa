from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel, ValidationError

from scripts.packages.configuration_management.checker import (
    check_inventory,
    check_web_editable_reachability,
    run_check,
)
from scripts.packages.configuration_management.models import (
    AccessEvidence,
    ApplyRule,
    ApplyTiming,
    ConfigurationAccess,
    ConfigurationAction,
    ConfigurationOwner,
    ConfigurationPrincipal,
    ConfigurationSurface,
    ManagementAccessEntry,
    ManagementAccessInventory,
    OngoingWorkEffect,
    ValueExposure,
    expected_setting_owners,
    flatten_model_paths,
)


class FixtureNestedSettings(BaseModel):
    leaf: str


class FixtureSettings(BaseModel):
    scalar: str
    nested: FixtureNestedSettings
    nested_collection: list[FixtureNestedSettings]
    primitive_collection: list[str]


class FixtureEditableSettings(BaseModel):
    allowed: str
    blocked: str


class FixtureAllowedRequest(BaseModel):
    allowed: str


class FixtureFullRequest(BaseModel):
    allowed: str
    blocked: str


def _entry(
    path: str,
    *,
    owner: ConfigurationOwner = ConfigurationOwner.DATABASE,
    surface: ConfigurationSurface = ConfigurationSurface.ADMIN_UI,
    actions: tuple[ConfigurationAction, ...] = (ConfigurationAction.READ, ConfigurationAction.UPDATE),
    reason: str | None = None,
) -> ManagementAccessEntry:
    return ManagementAccessEntry(
        path=path,
        owner=owner,
        access=(
            ConfigurationAccess(
                surface=surface,
                principal=ConfigurationPrincipal.ADMINISTRATOR,
                actions=actions,
                evidence=(AccessEvidence(source="fixture.py", symbol="fixture"),),
            ),
        ),
        value_exposure=ValueExposure.VISIBLE,
        reason=reason,
    )


def _fixture_inventory(paths: tuple[str, ...]) -> ManagementAccessInventory:
    return ManagementAccessInventory(
        settings=tuple(_entry(path, actions=(ConfigurationAction.READ,)) for path in paths)
    )


def test_flatten_model_paths_expands_nested_models_but_not_primitive_collections() -> None:
    assert flatten_model_paths(FixtureSettings, "fixture") == (
        "fixture.scalar",
        "fixture.nested.leaf",
        "fixture.nested_collection[].leaf",
        "fixture.primitive_collection",
    )


def test_check_inventory_accepts_independent_expected_paths_and_owners() -> None:
    expected = {
        "fixture.scalar": ConfigurationOwner.DATABASE,
        "fixture.nested.leaf": ConfigurationOwner.DATABASE,
    }
    inventory = _fixture_inventory(tuple(expected))

    assert check_inventory(inventory, expected) == []


def test_check_inventory_reports_missing_unknown_duplicate_and_owner_mismatch() -> None:
    expected = {
        "fixture.scalar": ConfigurationOwner.DATABASE,
        "fixture.nested.leaf": ConfigurationOwner.DATABASE,
    }
    inventory = ManagementAccessInventory(
        settings=(
            _entry("fixture.scalar", actions=(ConfigurationAction.READ,)),
            _entry("fixture.scalar", actions=(ConfigurationAction.READ,)),
            _entry("fixture.unknown", actions=(ConfigurationAction.READ,)),
            _entry("fixture.nested.leaf", owner=ConfigurationOwner.ENVIRONMENT, actions=(ConfigurationAction.READ,)),
        ),
    )

    issues = check_inventory(inventory, expected)

    assert issues == [
        "duplicate inventory path 'fixture.scalar' (2 entries)",
        "unknown inventory path 'fixture.unknown'",
        "inventory path 'fixture.nested.leaf' has owner 'environment', expected 'database'",
    ]


def test_check_inventory_reports_missing_expected_path() -> None:
    expected = {
        "fixture.scalar": ConfigurationOwner.DATABASE,
        "fixture.nested.leaf": ConfigurationOwner.DATABASE,
    }

    assert check_inventory(_fixture_inventory(("fixture.scalar",)), expected) == [
        "missing inventory path 'fixture.nested.leaf'",
    ]


def test_expected_setting_owners_includes_provider_record_and_write_only_secret() -> None:
    expected = expected_setting_owners()

    assert expected["provider_config[].stream_first_token_timeout_seconds"] is ConfigurationOwner.PROVIDER
    assert expected["provider_config[].stream_inter_chunk_timeout_seconds"] is ConfigurationOwner.PROVIDER
    assert expected["provider_config[].api_key"] is ConfigurationOwner.PROVIDER


def test_apply_rule_is_rejected_for_read_only_access() -> None:
    with pytest.raises(ValidationError, match="read-only access cannot declare an apply rule"):
        ConfigurationAccess(
            surface=ConfigurationSurface.ADMIN_API,
            principal=ConfigurationPrincipal.ADMINISTRATOR,
            actions=(ConfigurationAction.READ,),
            evidence=(AccessEvidence(source="fixture.py", symbol="fixture"),),
            apply=ApplyRule(timing=ApplyTiming.AFTER_SAVE, ongoing_work=OngoingWorkEffect.UNCHANGED),
        )


def test_provider_secret_cannot_be_declared_readable_through_admin_api() -> None:
    entry = _entry(
        "provider_config[].api_key",
        owner=ConfigurationOwner.PROVIDER,
        surface=ConfigurationSurface.ADMIN_API,
        actions=(ConfigurationAction.READ,),
    )

    assert check_inventory(
        ManagementAccessInventory(settings=(entry,)),
        {"provider_config[].api_key": ConfigurationOwner.PROVIDER},
    ) == ["admin API read access for 'provider_config[].api_key' is not present in ProviderResponse"]


def test_check_web_editable_reachability_reports_missing_put_field() -> None:
    inventory = ManagementAccessInventory(
        settings=(
            _entry("fixture.allowed", actions=(ConfigurationAction.UPDATE,)),
            _entry("fixture.blocked", actions=(ConfigurationAction.UPDATE,)),
        ),
    )

    issues = check_web_editable_reachability(
        inventory,
        (("fixture", FixtureEditableSettings, FixtureAllowedRequest),),
    )

    assert issues == [
        "web-editable inventory path 'fixture.blocked' is not present in PUT request model for 'fixture'",
        "PUT request model for 'fixture' does not expose the domain path 'fixture.blocked'",
    ]


def test_check_web_editable_reachability_reports_non_editable_put_field() -> None:
    inventory = ManagementAccessInventory(
        settings=(
            _entry("fixture.allowed", actions=(ConfigurationAction.UPDATE,)),
            _entry(
                "fixture.blocked",
                actions=(ConfigurationAction.READ,),
                reason="This field is intentionally read-only.",
            ),
        ),
    )

    issues = check_web_editable_reachability(
        inventory,
        (("fixture", FixtureEditableSettings, FixtureFullRequest),),
    )

    assert issues == [
        "PUT request model path 'fixture.blocked' is not declared web_editable for 'fixture'",
    ]


def test_management_access_rejects_duplicate_actions_and_requires_source_evidence() -> None:
    with pytest.raises(ValidationError, match="same action must not be duplicated"):
        ManagementAccessEntry(
            path="fixture.scalar",
            owner=ConfigurationOwner.DATABASE,
            value_exposure=ValueExposure.VISIBLE,
            access=(
                ConfigurationAccess(
                    surface=ConfigurationSurface.ADMIN_UI,
                    principal=ConfigurationPrincipal.ADMINISTRATOR,
                    actions=(ConfigurationAction.READ,),
                    evidence=(AccessEvidence(source="fixture.py", symbol="fixture"),),
                ),
                ConfigurationAccess(
                    surface=ConfigurationSurface.ADMIN_UI,
                    principal=ConfigurationPrincipal.ADMINISTRATOR,
                    actions=(ConfigurationAction.READ,),
                    evidence=(AccessEvidence(source="fixture.py", symbol="fixture"),),
                ),
            ),
        )


def test_inventory_uses_closed_vocabularies_and_forbids_extra_fields() -> None:
    with pytest.raises(ValidationError):
        ManagementAccessInventory.model_validate(
            {
                "settings": [
                    {
                        "path": "fixture.scalar",
                        "owner": "operator",
                        "access": [
                            {
                                "surface": "admin_api",
                                "principal": "administrator",
                                "actions": ["write"],
                                "evidence": [],
                            }
                        ],
                        "value_exposure": "visible",
                        "unexpected": True,
                    }
                ],
            }
        )


def test_repository_inventory_is_closed_over_the_three_input_models() -> None:
    project_root = Path(__file__).resolve().parents[3]

    assert run_check(project_root) == []
