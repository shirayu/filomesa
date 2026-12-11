"""Representative two-tab E2E coverage for model lease ownership and release-all."""

from __future__ import annotations

from collections.abc import Generator

import pytest
from playwright.sync_api import Page, Response, Route, expect

from tests.e2e.auth_helpers import login_fresh_as_user
from tests.e2e.openai_mock_provider import (
    E2EOpenAIProvider,
    E2EProviderRegistration,
    delete_e2e_openai_provider_config,
    make_e2e_provider_id,
    register_e2e_openai_provider,
    smoke_test_e2e_openai_provider,
)

from .helpers import ensure_model_selected, prepare_page, use_tab_owned_running_models_stream


def _serve_running_model(route: Route, provider: E2EOpenAIProvider) -> None:
    route.fulfill(
        status=200,
        content_type="text/event-stream",
        body=f'data: {{"running_models":["{provider.wire_model_id}"]}}\n\n',
    )


def _prepare_model_lease_page(page: Page, provider: E2EOpenAIProvider) -> Page:
    use_tab_owned_running_models_stream(page)
    page.unroute("**/api/models/running/stream")
    page.route("**/api/models/running/stream", lambda route: _serve_running_model(route, provider))
    return page


@pytest.fixture()
def configured_model_lease_e2e_provider(
    base_url: str,
    admin_credentials: dict[str, str],
    # lint: primitive-type-exempt - pytest xdist worker isolation key
    worker_id: str,
) -> Generator[E2EOpenAIProvider]:
    provider = E2EOpenAIProvider(provider_id=make_e2e_provider_id(f"{worker_id}-model-lease"), model_management=True)
    provider.start()
    registration: E2EProviderRegistration | None = None
    try:
        registration = register_e2e_openai_provider(
            base_url=base_url,
            admin_credentials=admin_credentials,
            provider=provider,
        )
        smoke_test_e2e_openai_provider(
            base_url=base_url,
            admin_credentials=admin_credentials,
            provider=provider,
            registration=registration,
        )
        yield provider
    finally:
        if registration is not None and not registration.deleted:
            delete_e2e_openai_provider_config(
                base_url=base_url,
                admin_credentials=admin_credentials,
                registration=registration,
            )
        provider.stop()


@pytest.mark.e2e
def test_model_lease_acquire_release_all_and_explicit_reacquire_converge(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_model_lease_e2e_provider: E2EOpenAIProvider,
) -> None:
    """Two tabs converge through ownership-aware acquire, release-all, and a later explicit acquire."""
    provider = configured_model_lease_e2e_provider
    model = provider.wire_model_id
    tab_a = _prepare_model_lease_page(prepare_page(page), provider)
    login_fresh_as_user(tab_a, frontend_url, worker_test_user_credentials)

    acquire_responses = 0

    def count_acquire(response: Response) -> None:
        nonlocal acquire_responses
        request = response.request
        if request.method == "POST" and response.url.endswith("/api/models/leases"):
            acquire_responses += 1

    tab_a.on("response", count_acquire)
    tab_a.goto(f"{frontend_url}/chat?model={model}")
    ensure_model_selected(tab_a, model)
    lock_button_a = tab_a.get_by_role("button", name="Protect this model from unloading", exact=True)
    expect(lock_button_a).to_be_visible(timeout=20_000)
    lock_button_a.click()
    expect(
        tab_a.get_by_role(
            "button",
            name="Release unload protection; an active generation may stop if the model is unloaded",
            exact=True,
        )
    ).to_be_visible(timeout=20_000)

    tab_b = _prepare_model_lease_page(tab_a.context.new_page(), provider)
    tab_b.goto(f"{frontend_url}/chat?model={model}")
    ensure_model_selected(tab_b, model)
    release_all_button_b = tab_b.get_by_role("button", name="Release the model lease in all tabs", exact=True)
    expect(release_all_button_b).to_be_visible(timeout=20_000)

    release_all_button_b.click()
    confirm_button = tab_b.get_by_role("button", name="Release in all tabs", exact=True)
    expect(confirm_button).to_be_visible(timeout=5_000)
    confirm_button.click()

    expect(tab_a.get_by_role("button", name="Protect this model from unloading", exact=True)).to_be_visible(
        timeout=20_000
    )
    expect(tab_b.get_by_role("button", name="Protect this model from unloading", exact=True)).to_be_visible(
        timeout=20_000
    )
    assert acquire_responses == 1

    tab_a.get_by_role("button", name="Protect this model from unloading", exact=True).click()
    expect(
        tab_a.get_by_role(
            "button",
            name="Release unload protection; an active generation may stop if the model is unloaded",
            exact=True,
        )
    ).to_be_visible(timeout=20_000)
    expect(tab_b.get_by_role("button", name="Release the model lease in all tabs", exact=True)).to_be_visible(
        timeout=20_000
    )
    assert acquire_responses == 2
