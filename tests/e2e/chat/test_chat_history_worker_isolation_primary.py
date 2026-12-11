"""Primary participant for the controlled chat-history worker isolation run."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from playwright.sync_api import Page

from tests.e2e.chat.chat_history_parallel import run_chat_history_search_pagination_contract


@pytest.mark.e2e
@pytest.mark.controlled_chat_history
def test_chat_history_search_pagination_worker_primary(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    record_property: Callable[[str, object], None],
    worker_id: str,
) -> None:
    """Run the exact-count history mutation from the primary worker account."""
    record_property("xdist_worker_id", worker_id)
    assert (
        run_chat_history_search_pagination_contract(
            page=page,
            frontend_url=frontend_url,
            worker_test_user_credentials=worker_test_user_credentials,
        )
        == 21
    )
