"""Regression tests for partial revision-scenario provider teardown."""

from __future__ import annotations

import pytest
import requests

from tests.e2e import conftest as e2e_conftest
from tests.e2e import openai_mock_provider
from tests.e2e.conftest import cleanup_revision_scenario_provider
from tests.e2e.openai_mock_provider import E2EProviderRegistration, register_e2e_openai_provider


class _StubProvider:
    provider_id = "test-provider"
    base_url = "http://provider/v1"
    wire_model_id = "test-provider/mock"

    def __init__(self) -> None:
        self.start_calls = 0
        self.stop_calls = 0

    def start(self) -> None:
        self.start_calls += 1

    def stop(self) -> None:
        self.stop_calls += 1


class _StubResponse:
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code

    def raise_for_status(self) -> None:
        return


class _StubSession:
    def __init__(self, create_status: int) -> None:
        self.create_status = create_status
        self.calls: list[tuple[str, dict[str, object]]] = []

    def post(self, url: str, **kwargs: object) -> _StubResponse:
        self.calls.append(("POST " + url, kwargs))
        return _StubResponse(self.create_status)

    def put(self, url: str, **kwargs: object) -> _StubResponse:
        self.calls.append(("PUT " + url, kwargs))
        return _StubResponse(200)


def test_provider_stops_when_registration_deletion_fails() -> None:
    provider = _StubProvider()
    registration = E2EProviderRegistration(
        provider,  # pyright: ignore[reportArgumentType]  # stub provider exercises partial cleanup
        requests.Session(),
        {},
    )

    def delete_config() -> None:
        raise RuntimeError("configuration deletion failed")

    with pytest.raises(RuntimeError, match="configuration deletion failed"):
        cleanup_revision_scenario_provider(
            registration=registration,
            provider=provider,  # pyright: ignore[reportArgumentType]  # stub provider exercises partial cleanup
            delete_config=delete_config,
        )

    assert provider.stop_calls == 1
    assert not registration.deleted


def test_server_stops_without_registration() -> None:
    provider = _StubProvider()

    cleanup_revision_scenario_provider(
        registration=None,
        provider=provider,  # pyright: ignore[reportArgumentType]  # stub provider exercises unconfigured cleanup
        delete_config=lambda: pytest.fail("unacquired registration must not be deleted"),
    )

    assert provider.stop_calls == 1


@pytest.mark.parametrize("create_status, expected_methods", [(201, ["POST"]), (400, ["POST", "PUT"])])
def test_provider_registration_acquires_create_or_update_receipt(
    monkeypatch: pytest.MonkeyPatch,
    create_status: int,
    expected_methods: list[str],
) -> None:
    provider = _StubProvider()
    session = _StubSession(create_status)

    def fake_login(*_args: object) -> tuple[_StubSession, dict[str, str]]:
        return session, {"X-CSRF-Token": "csrf"}

    monkeypatch.setattr(openai_mock_provider, "_login_admin", fake_login)

    registration = register_e2e_openai_provider(
        base_url="http://frontend",
        admin_credentials={"username": "admin", "password": "password"},
        provider=provider,  # pyright: ignore[reportArgumentType]  # stub provider exercises registration paths
    )

    assert registration.registered
    assert [method.split(" ", 1)[0] for method, _kwargs in session.calls] == expected_methods
    if create_status == 400:
        update_payload = session.calls[1][1]["json"]
        assert isinstance(update_payload, dict)
        assert "is_default" not in update_payload


def test_provider_lifecycle_deletes_registration_when_smoke_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = _StubProvider()
    registration = E2EProviderRegistration(provider, requests.Session(), {})  # pyright: ignore[reportArgumentType]  # stub provider exercises lifecycle ownership
    deleted: list[bool] = []

    def fake_register(**_kwargs: object) -> E2EProviderRegistration:
        return registration

    monkeypatch.setattr(e2e_conftest, "register_e2e_openai_provider", fake_register)

    def fail_smoke(**_kwargs: object) -> None:
        raise RuntimeError("smoke failed")

    monkeypatch.setattr(e2e_conftest, "smoke_test_e2e_openai_provider", fail_smoke)

    def delete_config(**_kwargs: object) -> None:
        registration.mark_deleted()
        deleted.append(True)

    monkeypatch.setattr(e2e_conftest, "delete_e2e_openai_provider_config", delete_config)

    with pytest.raises(RuntimeError, match="smoke failed"):
        next(
            e2e_conftest._revision_scenario_provider_lifecycle(
                base_url="http://frontend",
                admin_credentials={"username": "admin", "password": "password"},
                provider=provider,  # pyright: ignore[reportArgumentType]  # stub provider exercises lifecycle ownership
            )
        )

    assert deleted == [True]
    assert registration.deleted
    assert provider.stop_calls == 1


def test_configured_provider_lifecycle_deletes_registration_when_smoke_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = _StubProvider()
    registration = E2EProviderRegistration(provider, requests.Session(), {})  # pyright: ignore[reportArgumentType] - stub provider exercises lifecycle ownership
    deleted: list[bool] = []

    def fake_register(**_kwargs: object) -> E2EProviderRegistration:
        return registration

    monkeypatch.setattr(e2e_conftest, "register_e2e_openai_provider", fake_register)

    def fail_smoke(**_kwargs: object) -> None:
        raise RuntimeError("smoke failed")

    monkeypatch.setattr(e2e_conftest, "smoke_test_e2e_openai_provider", fail_smoke)

    def delete_config(**_kwargs: object) -> None:
        registration.mark_deleted()
        deleted.append(True)

    monkeypatch.setattr(e2e_conftest, "delete_e2e_openai_provider_config", delete_config)

    with pytest.raises(RuntimeError, match="smoke failed"):
        next(
            e2e_conftest._configured_e2e_provider_lifecycle(
                base_url="http://frontend",
                admin_credentials={"username": "admin", "password": "password"},
                provider=provider,  # pyright: ignore[reportArgumentType] - stub provider exercises registration paths
            )
        )

    assert deleted == [True]
    assert registration.deleted
    assert provider.stop_calls == 1


@pytest.mark.parametrize("create_status, expected_methods", [(201, ["POST"]), (400, ["POST", "PUT"])])
def test_provider_lifecycle_connects_each_registration_branch_to_smoke_cleanup(
    monkeypatch: pytest.MonkeyPatch,
    create_status: int,
    expected_methods: list[str],
) -> None:
    provider = _StubProvider()
    session = _StubSession(create_status)
    registration: E2EProviderRegistration | None = None

    def fake_login(*_args: object) -> tuple[_StubSession, dict[str, str]]:
        return session, {"X-CSRF-Token": "csrf"}

    monkeypatch.setattr(openai_mock_provider, "_login_admin", fake_login)

    def fail_smoke(**_kwargs: object) -> None:
        raise RuntimeError("smoke failed")

    monkeypatch.setattr(e2e_conftest, "smoke_test_e2e_openai_provider", fail_smoke)

    def delete_config(**_kwargs: object) -> None:
        assert registration is not None
        registration.mark_deleted()

    monkeypatch.setattr(e2e_conftest, "delete_e2e_openai_provider_config", delete_config)

    def register(*, base_url: str, admin_credentials: dict[str, str], provider: object) -> E2EProviderRegistration:
        nonlocal registration
        registration = register_e2e_openai_provider(
            base_url=base_url,
            admin_credentials=admin_credentials,
            provider=provider,  # pyright: ignore[reportArgumentType]  # stub provider exercises registration paths
        )
        return registration

    monkeypatch.setattr(e2e_conftest, "register_e2e_openai_provider", register)

    with pytest.raises(RuntimeError, match="smoke failed"):
        next(
            e2e_conftest._revision_scenario_provider_lifecycle(
                base_url="http://frontend",
                admin_credentials={"username": "admin", "password": "password"},
                provider=provider,  # pyright: ignore[reportArgumentType]  # stub provider exercises lifecycle ownership
            )
        )

    assert registration is not None
    assert [method.split(" ", 1)[0] for method, _kwargs in session.calls] == expected_methods
    assert registration.deleted
    assert provider.stop_calls == 1
