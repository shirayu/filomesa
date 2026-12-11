"""Regression tests for revision convergence row-to-ledger identity mapping (I1/I2).

The row-wiring layer connects the five revision convergence manifest rows to real,
browser-parametrized pytest node ids (e.g. ``...mutation[chromium]``). This
independently proves the mapping from a collected node id to its manifest
``scenario_id`` matches the manifest's own closed row set, so a row rename or a
mapping typo fails closed instead of silently landing in the ledger's
"unregistered" bucket.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.e2e.conftest import (
    REVISION_CONVERGENCE_ROW_FUNCTION_NAMES,
    REVISION_CONVERGENCE_ROW_MODULE_PATH,
    _revision_convergence_row_scenario_id,
)

MANIFEST_PATH = Path(__file__).parents[2] / "e2e" / "fixtures" / "multi_tab_revision_convergence_scenarios.json"


def _manifest_scenario_ids() -> set[str]:
    document = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    return {row["scenario_id"] for row in document["scenarios"]}


def test_row_function_names_cover_exactly_the_manifest_scenario_ids() -> None:
    assert set(REVISION_CONVERGENCE_ROW_FUNCTION_NAMES.values()) == _manifest_scenario_ids()


@pytest.mark.parametrize(("function_name", "scenario_id"), REVISION_CONVERGENCE_ROW_FUNCTION_NAMES.items())
def test_browser_parametrized_node_id_resolves_to_its_scenario_id(function_name: str, scenario_id: str) -> None:
    node_id = f"{REVISION_CONVERGENCE_ROW_MODULE_PATH}::{function_name}[chromium]"

    assert _revision_convergence_row_scenario_id(node_id) == scenario_id


def test_unparametrized_and_bare_node_ids_also_resolve() -> None:
    function_name = next(iter(REVISION_CONVERGENCE_ROW_FUNCTION_NAMES))
    expected = REVISION_CONVERGENCE_ROW_FUNCTION_NAMES[function_name]

    assert _revision_convergence_row_scenario_id(f"{REVISION_CONVERGENCE_ROW_MODULE_PATH}::{function_name}") == (
        expected
    )


def test_unrelated_node_ids_do_not_resolve() -> None:
    assert _revision_convergence_row_scenario_id(f"{REVISION_CONVERGENCE_ROW_MODULE_PATH}::test_unwired") is None
    assert (
        _revision_convergence_row_scenario_id(
            "tests/e2e/multi_tab/test_multi_tab_remote_presentation.py::"
            "test_remote_presentation_immediate_and_pending_apply_across_tabs[chromium]"
        )
        is None
    )
