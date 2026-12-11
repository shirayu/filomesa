"""Presentation helpers for chat session save routes."""

from filomesa.domain.entities.user import User
from filomesa.presentation.mappers import (
    build_chat_message_response_list,
    build_chat_session_response,
    build_domain_messages,
)
from filomesa.presentation.schemas.requests.chat import CreateChatSessionRequest
from filomesa.presentation.schemas.responses.chat import SaveChatSessionResponse
from filomesa.usecase.chat.save_chat_messages import SaveChatMessagesUseCase, SaveChatMessagesUseCaseRequest
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedSessionCreateIntent,
)


async def execute_create_session_save(
    *,
    request: CreateChatSessionRequest,
    current_user: User,
    usecase: SaveChatMessagesUseCase,
    create_intent: PersistedSessionCreateIntent,
    caller_kind: PersistedMutationCallerKind,
) -> SaveChatSessionResponse:
    assert current_user.id is not None
    usecase_request = SaveChatMessagesUseCaseRequest(
        messages=build_domain_messages(request.messages),
        user_id=current_user.id,
        session_id=None,
        session_title=request.session_title,
        expected_revision=None,
        caller_kind=caller_kind,
        create_intent=create_intent,
    )
    result = await usecase.execute(usecase_request)
    return SaveChatSessionResponse(
        session=build_chat_session_response(result.session),
        saved_message_count=len(result.saved_messages),
        saved_messages=await build_chat_message_response_list(result.saved_messages, result.media_part_metadata),
    )
