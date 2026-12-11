"""Regression: provider registration + model selection must converge to the worker's own
model under parallel xdist execution, independent of the full cross-tab representative E2E
in test_multi_tab_stream_convergence.py. This isolates the narrower mechanism (shared model list ordering
across worker-registered providers, and selection surviving a re-fetch) without needing
two tabs or cross-tab convergence.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.auth_helpers import login_as_user
from tests.e2e.openai_mock_provider import E2EOpenAIProvider


def _combobox_text(page: Page) -> str:
    return page.get_by_test_id("model-select-trigger").inner_text()


@pytest.mark.e2e
def test_model_combobox_converges_to_own_worker_model_and_survives_reload(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """The combobox settles on this worker's own model and keeps it across a fresh page load.

        Regression target: selectDefaultModel used to re-derive selectedModel from
        defaultModel/models[0] on every fetch (frontend/src/hooks/resources/useModels.ts). Under
        parallel xdist execution, /api/models merges every worker's registered provider (see
        filomesa/usecase/chat/list_models.py), ordered by registration, so another worker's model
        could surface as models[0] and get re-selected. This test isolates that mechanism (provider
    registration + model list convergence) without the two-tab cross-tab convergence that
    test_multi_tab_stream_convergence.py's representative E2E also exercises.
    """
    provider = configured_e2e_openai_provider

    login_as_user(page, frontend_url, worker_test_user_credentials)
    page.goto(f"{frontend_url}/chat?model={provider.wire_model_id}")
    expect(page.get_by_test_id("model-select-trigger")).to_contain_text(provider.wire_model_id, timeout=10_000)
    assert _combobox_text(page) == provider.wire_model_id

    # A fresh page load re-runs the same fetch-models + URL-sync race as the first goto did.
    page.goto(f"{frontend_url}/chat?model={provider.wire_model_id}")
    expect(page.get_by_test_id("model-select-trigger")).to_contain_text(provider.wire_model_id, timeout=10_000)
    assert _combobox_text(page) == provider.wire_model_id
