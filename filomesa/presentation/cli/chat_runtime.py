from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

from pydantic import BaseModel, ConfigDict

from filomesa.domain.constants import PaginationSettings
from filomesa.domain.entities.chat_message import interrupted_without_output
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.content_part_operations import extract_display_text
from filomesa.domain.value_objects.generation_record import GenerationRecord
from filomesa.domain.value_objects.identifiers import SessionId, SessionRevision, generate_message_id
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.presentation.cli.chat_streaming import stream_completion
from filomesa.presentation.constants import APIPrefix, APIRoute
from filomesa.presentation.schemas.export import ChatPortableDocument
from filomesa.presentation.schemas.requests.chat import (
    CreateChatSessionRequest,
    SaveChatMessageRequest,
    UpdateChatSessionMessagesRequest,
)
from filomesa.presentation.schemas.responses.chat import (
    ChatMessageResponse,
    ChatSessionListResponse,
    SaveChatSessionResponse,
)


class ConversationState(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    session_id: SessionId | None = None
    session_revision: SessionRevision | None = None
    messages: list[ChatMessageResponse] = []

    @property
    def latest_message_id(self) -> Any:
        if not self.messages:
            return None
        return self.messages[-1].id

    def completion_messages(self) -> list[dict[str, str]]:
        return [
            {"role": message.role.value, "content": extract_display_text(message.parts)}
            for message in self.messages
            if not interrupted_without_output(message.role, message.parts, message.generation_result)
        ]

    def sync_saved_messages(self, response: SaveChatSessionResponse) -> None:
        self.session_id = response.session.id
        self.session_revision = response.session.revision
        self.messages.extend(response.saved_messages)


class ChatConversationRuntime:
    """Client-side runtime for CLI chat/session operations."""

    def __init__(self, client: Any) -> None:
        self._client = client

    def create_state(self) -> ConversationState:
        return ConversationState()

    # lint: primitive-type-exempt - CLI transport boundary
    def load_state(self, session_id: str, *, page_size: int = PaginationSettings.MAX_LIMIT) -> ConversationState:
        # lint: primitive-type-exempt - transport boundary representation
        loaded_session_id, loaded_session_revision, all_messages = self.fetch_session_history(
            session_id, page_size=page_size
        )
        ordered_messages = ensure_linear_history(all_messages)
        return ConversationState(
            session_id=loaded_session_id,
            session_revision=loaded_session_revision,
            messages=ordered_messages,
        )

    def fetch_session_history(
        self,
        # lint: primitive-type-exempt - CLI transport boundary
        session_id: str,
        *,
        page_size: int = PaginationSettings.MAX_LIMIT,
    ) -> tuple[SessionId | None, SessionRevision | None, list[ChatMessageResponse]]:
        """Fetch all session history pages without imposing linearity constraints."""
        offset = 0
        all_messages: list[ChatMessageResponse] = []
        seen_ids: set[Any] = set()
        loaded_session_id: SessionId | None = None
        loaded_session_revision: SessionRevision | None = None

        while True:
            path = build_path_with_query(
                f"{APIPrefix.API}{APIRoute.CHAT_SESSION_EXPORT.format(session_id=session_id)}",
                {"offset": offset, "limit": page_size, "order": "asc"},
            )
            response = self._client.request_model("GET", path, response_model=ChatPortableDocument)
            if loaded_session_id is None:
                # lint: primitive-type-exempt - transport boundary representation
                loaded_session_id = response.session.id
                loaded_session_revision = response.session.revision

            new_messages = [message for message in response.messages if message.id not in seen_ids]
            for message in new_messages:
                if message.id is not None:
                    seen_ids.add(message.id)
            all_messages.extend(new_messages)

            if not new_messages or len(new_messages) < page_size:
                break
            offset += len(new_messages)

        return loaded_session_id, loaded_session_revision, all_messages

    def list_sessions(self, *, offset: int, limit: int, page_size: int = PaginationSettings.DEFAULT_LIMIT) -> list[Any]:
        collected: list[Any] = []
        page = 0

        while len(collected) < offset + limit:
            path = build_path_with_query(
                f"{APIPrefix.API}{APIRoute.CHAT_SESSIONS}",
                {"page": page, "limit": min(page_size, max(limit, 1))},
            )
            response = self._client.request_model("GET", path, response_model=ChatSessionListResponse)
            collected.extend(response.sessions)
            if not response.has_more:
                break
            page = response.next_page if response.next_page is not None else page + 1

        return collected[offset : offset + limit]

    def stream_completion(self, *, model: str, messages: list[dict[str, str]]) -> tuple[str, GenerationRecord | None]:
        return stream_completion(self._client, model=model, messages=messages)

    def save_turn(
        self,
        *,
        state: ConversationState,
        prompt: str,
        assistant_text: str,
        assistant_metadata: GenerationRecord | None,
    ) -> ConversationState:
        user_created_at = datetime.now(UTC)
        assistant_created_at = datetime.now(UTC)
        user_id = generate_message_id()
        # lint: primitive-type-exempt - transport boundary representation
        assistant_id = generate_message_id()

        messages = [
            SaveChatMessageRequest(
                id=user_id,
                parent_chat_message_id=state.latest_message_id,
                created_at=user_created_at,
                role=MessageRole.USER,
                parts=[TextPart(type=ContentPartType.TEXT, text=prompt)],
            ),
            SaveChatMessageRequest(
                id=assistant_id,
                parent_chat_message_id=user_id,
                created_at=assistant_created_at,
                role=MessageRole.ASSISTANT,
                parts=[TextPart(type=ContentPartType.TEXT, text=assistant_text)],
                generation_request=assistant_metadata.request if assistant_metadata else None,
                generation_result=assistant_metadata.result if assistant_metadata else None,
                generation_telemetry=assistant_metadata.telemetry if assistant_metadata else None,
            ),
        ]
        if state.session_id is None:
            request_model = CreateChatSessionRequest(messages=messages)
            method = "POST"
            path = f"{APIPrefix.API}{APIRoute.CHAT_SESSIONS}"
        else:
            if state.session_revision is None:
                raise AppException(
                    ValidationErrorCode.FIELD_REQUIRED,
                    message="session_revision is required when saving an existing chat session.",
                )
            request_model = UpdateChatSessionMessagesRequest(
                expected_revision=state.session_revision,
                messages=messages,
            )
            method = "PUT"
            path = f"{APIPrefix.API}{APIRoute.CHAT_SESSION_BY_ID}".format(session_id=state.session_id)
        response = self._client.request_model(
            method,
            path,
            response_model=SaveChatSessionResponse,
            json_body=request_model.model_dump(mode="json", exclude_none=True),
        )
        state.sync_saved_messages(response)
        return state


def build_path_with_query(path: str, query_params: dict[str, Any]) -> str:
    query_string = urlencode(query_params)
    return f"{path}?{query_string}" if query_string else path


def ensure_linear_history(messages: list[ChatMessageResponse]) -> list[ChatMessageResponse]:
    if not messages:
        return []

    child_by_parent: dict[Any, ChatMessageResponse] = {}
    roots: list[ChatMessageResponse] = []
    messages_by_id: dict[Any, ChatMessageResponse] = {}

    for message in messages:
        messages_by_id[message.id] = message
        if message.parent_chat_message_id is None:
            roots.append(message)
            continue
        if message.parent_chat_message_id in child_by_parent:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                message="Session contains branches and cannot be resumed from the CLI.",
            )
        child_by_parent[message.parent_chat_message_id] = message

    if len(roots) != 1:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            message="Session is not a single linear history and cannot be resumed from the CLI.",
        )

    ordered_messages: list[ChatMessageResponse] = []
    current = roots[0]
    visited_ids: set[Any] = set()

    while True:
        if current.id in visited_ids:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                message="Session contains a cycle and cannot be resumed from the CLI.",
            )
        visited_ids.add(current.id)
        ordered_messages.append(current)
        next_message = child_by_parent.get(current.id)
        if next_message is None:
            break
        current = next_message

    if len(ordered_messages) != len(messages):
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            message="Session contains disconnected messages and cannot be resumed from the CLI.",
        )

    return ordered_messages
