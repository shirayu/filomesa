"""E2E tests for multi-provider model switching."""

from __future__ import annotations

import pytest
import requests

from filomesa.domain.value_objects.durable_runtime_contract import (
    RUNTIME_CONTRACT_VERSION_HEADER,
)
from filomesa.presentation.constants import AuthCookieName, AuthHeaderName
from tests.e2e.login_admission_helpers import post_login_with_retry
from tests.e2e.openai_mock_provider import E2EOpenAIProvider


def _login(base_url: str, credentials: dict[str, str]) -> requests.Session:
    session = requests.Session()
    session.headers["Origin"] = base_url
    response = post_login_with_retry(
        lambda: session.post(
            f"{base_url}/auth/login",
            data={"username": credentials["username"], "password": credentials["password"]},
            timeout=10,
        ),
        status_code=lambda response: response.status_code,
        response_headers=lambda response: response.headers,
    )
    response.raise_for_status()
    assert session.cookies.get(AuthCookieName.SESSION.value) is not None
    return session


def _csrf_headers(session: requests.Session) -> dict[str, str]:
    csrf_token = session.cookies.get(AuthCookieName.CSRF_TOKEN.value)
    assert csrf_token is not None
    return {
        AuthHeaderName.CSRF_TOKEN.value: csrf_token,
        RUNTIME_CONTRACT_VERSION_HEADER: "1",
    }


def _list_models(base_url: str, session: requests.Session) -> list[dict[str, object]]:
    response = session.get(
        f"{base_url}/api/models",
        timeout=10,
    )
    response.raise_for_status()
    payload = response.json()
    return payload.get("models", [])


def _post_completion(base_url: str, session: requests.Session, model_id: str) -> int:
    response = session.post(
        f"{base_url}/api/chat/completions",
        headers=_csrf_headers(session),
        json={
            "model": model_id,
            "messages": [{"role": "user", "content": "Hello"}],
            "stream": False,
        },
        timeout=30,
    )
    return response.status_code


@pytest.mark.e2e
def test_chat_completion_with_multiple_providers(
    base_url: str,
    test_user_credentials: dict[str, str],
    configured_e2e_openai_providers: tuple[E2EOpenAIProvider, E2EOpenAIProvider],
) -> None:
    """Ensure chat completion works for multiple provider-prefixed models."""
    session = _login(base_url, test_user_credentials)
    models = _list_models(base_url, session)
    model_ids: list[str] = []
    for model in models:
        model_id = model.get("id")
        if isinstance(model_id, str):
            model_ids.append(model_id)

    expected_model_ids = {provider.wire_model_id for provider in configured_e2e_openai_providers}
    assert expected_model_ids.issubset(model_ids)
    for model_id in expected_model_ids:
        status_code = _post_completion(base_url, session, model_id)
        assert status_code == 200
