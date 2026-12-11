"""API-level contract: foreign-owned chat resources are indistinguishable from missing ones.

Expected responses are pinned to the public not-found contract (error code, HTTP status, message)
instead of being derived from the code under test.
"""

import uuid
from collections.abc import Callable, Iterator
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from filomesa.domain.entities.user import User
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.server.exceptions import add_exception_handlers
from filomesa.presentation.api import chat_message_delete, chat_session_mutations, chat_sessions_detail, runtime_history
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.dependencies.infrastructure_dependencies import (
    get_chat_session_query,
    get_public_runtime_write_unit_of_work,
    get_settings,
    get_unit_of_work,
)
from filomesa.presentation.dependencies.media_dependencies import get_storage_service
from tests.settings_factory import make_test_settings
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.continue_assistant_message_helpers import make_session, text_message

SESSION_NOT_FOUND = ("error.chat.sessionNotFound", 404)
MESSAGE_NOT_FOUND = ("error.chat.messageNotFound", 404)
MESSAGE_NOT_FOUND_DETAIL = "Message not found"


class _World:
    def __init__(self, user_id: uuid.UUID) -> None:
        self.uow = StubUnitOfWork(initialize_session_settlements=True)
        self.user_id = user_id
        self.other_user_id = uuid.uuid4()
        self.own_session_id = uuid.uuid4()
        self.foreign_session_id = uuid.uuid4()
        self.own_other_session_id = uuid.uuid4()


@pytest.fixture
def world(sample_user: User) -> _World:
    assert sample_user.id is not None
    return _World(sample_user.id)


@pytest.fixture
def client_factory(world: _World, sample_user: User) -> Iterator[Callable[[], TestClient]]:
    app = FastAPI()
    app.state.settings = make_test_settings()
    add_exception_handlers(app)
    for module in (chat_sessions_detail, chat_message_delete, chat_session_mutations, runtime_history):
        app.include_router(module.router)
    app.dependency_overrides[get_current_user] = lambda: sample_user
    app.dependency_overrides[get_unit_of_work] = lambda: world.uow
    app.dependency_overrides[get_public_runtime_write_unit_of_work] = lambda: world.uow
    app.dependency_overrides[get_chat_session_query] = lambda: world.uow.chat_session_query
    app.dependency_overrides[get_storage_service] = lambda: MagicMock(spec=MediaStorageInterface)
    app.dependency_overrides[get_settings] = make_test_settings
    with TestClient(app, raise_server_exceptions=False) as client:
        yield lambda: client


async def _seed(world: _World) -> SimpleNamespace:
    uow = world.uow
    await uow.chat_session_command.create_session(make_session(world.own_session_id, world.user_id))
    await uow.chat_session_command.create_session(make_session(world.own_other_session_id, world.user_id))
    await uow.chat_session_command.create_session(make_session(world.foreign_session_id, world.other_user_id))
    foreign_message = text_message(
        message_id=uuid.uuid4(),
        session_id=world.foreign_session_id,
        user_id=world.other_user_id,
        role=MessageRole.USER,
        text="foreign",
        parent_id=None,
    )
    own_other_session_message = text_message(
        message_id=uuid.uuid4(),
        session_id=world.own_other_session_id,
        user_id=world.user_id,
        role=MessageRole.USER,
        text="own but elsewhere",
        parent_id=None,
    )
    await uow.chat_message_command.add_session_message(world.foreign_session_id, foreign_message)
    await uow.chat_message_command.add_session_message(world.own_other_session_id, own_other_session_message)
    return SimpleNamespace(foreign_message_id=foreign_message.id, own_other_message_id=own_other_session_message.id)


def _assert_error(response: httpx2.Response, expected: tuple[str, int], *, detail: str | None = None) -> None:
    code, status = expected
    body: dict[str, object] = response.json()
    assert response.status_code == status
    assert body["error_code"] == code
    if detail is not None:
        assert body["detail"] == detail


def _save_body(message_id: uuid.UUID) -> dict[str, object]:
    return {
        "session_title": "t",
        "messages": [{"id": str(message_id), "role": "user", "parts": [{"type": "text", "text": "x"}]}],
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("session_kind", ["foreign", "missing"])
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/sessions/{sid}/metadata"),
        ("GET", "/api/sessions/{sid}/export"),
        ("GET", "/api/sessions/{sid}/runtime/history"),
        ("DELETE", "/api/sessions/{sid}?expected_revision=1"),
        ("DELETE", "/api/sessions/{sid}/messages/{mid}?expected_revision=1"),
        ("DELETE", "/api/sessions/{sid}/messages/branches"),
    ],
)
async def test_session_scoped_routes_report_foreign_session_as_session_not_found(
    world: _World,
    client_factory: Callable[[], TestClient],
    session_kind: str,
    method: str,
    path: str,
) -> None:
    """Session reads and writes answer SESSION_NOT_FOUND for another user's session and for a missing one."""
    await _seed(world)
    sid = world.foreign_session_id if session_kind == "foreign" else uuid.uuid4()
    url = path.format(sid=sid, mid=uuid.uuid4())
    kwargs: dict[str, object] = {}
    if url.endswith("/branches"):
        kwargs["json"] = {"expected_revision": 1, "target_message_id": str(uuid.uuid4())}

    response = client_factory().request(method, url, json=kwargs.get("json"))

    _assert_error(response, SESSION_NOT_FOUND)
    assert "permission" not in str(response.json()["detail"]).lower()


@pytest.mark.asyncio
@pytest.mark.parametrize("message_kind", ["other_user_session", "own_other_session", "missing"])
async def test_message_delete_reports_message_outside_session_as_message_not_found(
    world: _World,
    client_factory: Callable[[], TestClient],
    message_kind: str,
) -> None:
    """A message outside the addressed session is MESSAGE_NOT_FOUND whoever owns it."""
    seeded = await _seed(world)
    message_id = {
        "other_user_session": seeded.foreign_message_id,
        "own_other_session": seeded.own_other_message_id,
        "missing": uuid.uuid4(),
    }[message_kind]
    client = client_factory()

    single = client.delete(f"/api/sessions/{world.own_session_id}/messages/{message_id}?expected_revision=1")
    branch = client.request(
        "DELETE",
        f"/api/sessions/{world.own_session_id}/messages/branches",
        json={"expected_revision": 1, "target_message_id": str(message_id)},
    )

    _assert_error(single, MESSAGE_NOT_FOUND)
    _assert_error(branch, MESSAGE_NOT_FOUND)


@pytest.mark.asyncio
@pytest.mark.parametrize("collision", ["other_user_session", "own_other_session"])
async def test_client_supplied_message_id_collision_is_one_uniform_not_found(
    world: _World,
    client_factory: Callable[[], TestClient],
    collision: str,
) -> None:
    """Saving a message ID owned by another session or user gives one response that does not reveal the owner."""
    seeded = await _seed(world)
    message_id = seeded.foreign_message_id if collision == "other_user_session" else seeded.own_other_message_id

    response = client_factory().post("/api/sessions", json=_save_body(message_id))

    _assert_error(response, MESSAGE_NOT_FOUND, detail=MESSAGE_NOT_FOUND_DETAIL)
    assert str(message_id) not in response.text
