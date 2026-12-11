"""Controlled primary model-selection isolation coverage."""

from __future__ import annotations

from pathlib import Path

import pytest
from playwright.sync_api import Page

from tests.e2e.chat.model_selection_parallel import (
    ModelSelectionCase,
    TerminalResult,
    run_model_selection_case,
)
from tests.e2e.openai_mock_provider import E2EOpenAIProvider


@pytest.mark.e2e
@pytest.mark.controlled_model_selection
def test_model_selection_parallel_case_primary(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
    request: pytest.FixtureRequest,
    # lint: primitive-type-exempt - pytest xdist worker isolation key
    worker_id: str,
    tmp_path: Path,
) -> None:
    artifact = run_model_selection_case(
        case_id=ModelSelectionCase.PRIMARY,
        page=page,
        frontend_url=frontend_url,
        worker_test_user_credentials=worker_test_user_credentials,
        configured_e2e_openai_provider=configured_e2e_openai_provider,
        request=request,
        worker_id=worker_id,
        tmp_path=tmp_path,
    )
    assert artifact.result is TerminalResult.PASS
