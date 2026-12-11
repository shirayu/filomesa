from __future__ import annotations

from pathlib import Path

import pytest

from scripts.lint.py.contracts.check_configuration_source_inventory import (
    ConfigurationLifecycle,
    ConfigurationSource,
    SourceInventory,
    SourceInventoryEntry,
    check_inventory,
    expected_variable_surface,
    run_check,
)


def _entry(
    variable: str,
    *,
    source: ConfigurationSource = ConfigurationSource.FIXED_DEFAULT,
    web_ui_eligible: bool = False,
    secret: bool = False,
) -> SourceInventoryEntry:
    return SourceInventoryEntry(
        variable=variable,
        source=source,
        owner="test owner",
        required_on_standard_path=False,
        secret=secret,
        lifecycle=ConfigurationLifecycle.NOT_PERSISTED,
        web_ui_eligible=web_ui_eligible,
        reason="fixture reason",
    )


def _inventory(*entries: SourceInventoryEntry) -> SourceInventory:
    return SourceInventory(settings=tuple(entries))


def test_check_inventory_accepts_matching_variable_surface() -> None:
    expected = {"FILOMESA_FOO", "FILOMESA_BAR"}
    inventory = _inventory(_entry("FILOMESA_FOO"), _entry("FILOMESA_BAR"))

    assert check_inventory(inventory, expected) == []


def test_check_inventory_flags_missing_variable() -> None:
    expected = {"FILOMESA_FOO", "FILOMESA_BAR"}
    inventory = _inventory(_entry("FILOMESA_FOO"))

    issues = check_inventory(inventory, expected)

    assert any("missing inventory entry for 'FILOMESA_BAR'" in issue for issue in issues)


def test_check_inventory_flags_unknown_variable() -> None:
    expected = {"FILOMESA_FOO"}
    inventory = _inventory(_entry("FILOMESA_FOO"), _entry("FILOMESA_GHOST"))

    issues = check_inventory(inventory, expected)

    assert any("'FILOMESA_GHOST' not found" in issue for issue in issues)


def test_check_inventory_flags_duplicate_variable() -> None:
    expected = {"FILOMESA_FOO"}
    inventory = _inventory(_entry("FILOMESA_FOO"), _entry("FILOMESA_FOO"))

    issues = check_inventory(inventory, expected)

    assert any("duplicate inventory variable 'FILOMESA_FOO'" in issue for issue in issues)


def test_web_ui_eligible_requires_db_owned_source() -> None:
    with pytest.raises(ValueError, match="web_ui_eligible=true requires source=db_owned_web_ui"):
        _entry("FILOMESA_FOO", source=ConfigurationSource.FIXED_DEFAULT, web_ui_eligible=True)

    # db_owned_web_ui is accepted
    _entry("FILOMESA_FOO", source=ConfigurationSource.DB_OWNED_WEB_UI, web_ui_eligible=True)


def test_expected_variable_surface_reads_env_template_and_compose_files(tmp_path: Path) -> None:
    compose_dir = tmp_path / "containers" / "prod"
    compose_dir.mkdir(parents=True)
    (compose_dir / "compose.yaml").write_text(
        "environment:\n"
        "  FILOMESA_REQUIRED: fixed\n"
        "  FILOMESA_OPTIONAL: fixed\n"
        "  FILOMESA_COMPOSE_ONLY: ${FILOMESA_COMPOSE_ONLY:?required}\n",
        encoding="utf-8",
    )
    (compose_dir / "compose.external-s3.yaml").write_text("services: {}\n", encoding="utf-8")

    surface = expected_variable_surface(tmp_path)

    assert surface == {"FILOMESA_REQUIRED", "FILOMESA_OPTIONAL", "FILOMESA_COMPOSE_ONLY"}


def test_run_check_against_the_real_repository_inventory() -> None:
    """The checked-in inventory must stay closed over the real containers/prod surface."""
    issues = run_check(Path(__file__).resolve().parents[3])

    assert issues == []
