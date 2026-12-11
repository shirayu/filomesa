from fastapi import APIRouter, Depends

from filomesa.domain.entities.user import User
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.usecase_dependencies import get_system_one_usecase
from filomesa.presentation.model_identifier import parse_model_identifier
from filomesa.presentation.schemas.error import CHAT_ENDPOINT_RESPONSES, ErrorResponse
from filomesa.presentation.schemas.requests.system_one import SystemOneRequest
from filomesa.presentation.schemas.responses.system_one import SystemOneResponse
from filomesa.usecase.system_one.system_one import SystemOneUseCase, SystemOneUseCaseRequest

router = APIRouter(prefix=APIPrefix.API, tags=[APITag.CHAT])


@router.post(
    APIRoute.SYSTEM_ONE,
    response_model=SystemOneResponse,
    responses={**CHAT_ENDPOINT_RESPONSES, 404: {"model": ErrorResponse}},
)
async def system_one(
    request: SystemOneRequest,
    current_user: User = Depends(get_current_user),
    usecase: SystemOneUseCase = Depends(get_system_one_usecase),
) -> SystemOneResponse:
    """Answer typed questions with a decision model.

    Stateless and non-streaming: nothing is stored as a chat session or message. This is a
    System One API, not an OpenAI Chat Completions extension, and requires a decision model on
    llama-swap v278 or newer. Images are referenced by uploaded media asset ID.
    """
    assert current_user.id is not None
    result = await usecase.execute(
        SystemOneUseCaseRequest(
            user_id=current_user.id,
            model_identifier=parse_model_identifier(request.model, field_name="model"),
            state=request.state,
            questions=request.questions,
            image_asset_ids=request.images,
        )
    )
    return SystemOneResponse(model=result.model, answers=result.answers, usage=result.usage)
