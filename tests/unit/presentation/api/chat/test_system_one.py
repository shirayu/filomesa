"""System One endpoint contract: request schema, response mapping, and OpenAPI description."""

from typing import Any
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.system_one import (
    SystemOneNoulAnswer,
    SystemOneQuestionType,
    SystemOneUsage,
)
from filomesa.presentation.api.system_one import system_one
from filomesa.presentation.app_factory import create_schema_app
from filomesa.presentation.schemas.requests.system_one import SystemOneRequest
from filomesa.usecase.system_one.system_one import SystemOneUseCase, SystemOneUseCaseRequest, SystemOneUseCaseResponse

_QUESTIONS: dict[str, Any] = {"angry": {"type": "noul", "instructions": "Angry?"}}


def _request(**overrides: Any) -> dict[str, Any]:
    return {"model": "llama/decider", "state": {"text": "hi"}, "questions": _QUESTIONS, **overrides}


@pytest.mark.asyncio
async def test_endpoint_maps_request_to_use_case_and_returns_typed_response(sample_user: User) -> None:
    usecase = AsyncMock(spec=SystemOneUseCase)
    usecase.execute.return_value = SystemOneUseCaseResponse(
        model="llama/decider",
        answers={"angry": SystemOneNoulAnswer(type=SystemOneQuestionType.NOUL, noul=0.25)},
        usage=SystemOneUsage(input_tokens=5, output_tokens=0),
    )
    asset_id = uuid4()

    response = await system_one(
        SystemOneRequest.model_validate(_request(images=[str(asset_id)])), current_user=sample_user, usecase=usecase
    )

    use_case_request: SystemOneUseCaseRequest = usecase.execute.await_args.args[0]
    assert use_case_request.user_id == sample_user.id
    assert use_case_request.model_identifier.provider_id == "llama"
    assert use_case_request.state == {"text": "hi"}
    assert use_case_request.image_asset_ids == [asset_id]
    assert response.model_dump(mode="json") == {
        "model": "llama/decider",
        "answers": {"angry": {"type": "noul", "noul": 0.25}},
        "usage": {"input_tokens": 5, "output_tokens": 0},
    }


@pytest.mark.parametrize(
    "payload",
    [
        _request(questions={}),
        _request(questions={"q": {"type": "rank", "instructions": "x"}}),
        _request(questions={"q": {"type": "score", "instructions": "x", "criteria": ["only one"]}}),
        _request(images=["data:image/png;base64,AAAA"]),
        _request(images=["https://example.com/a.png"]),
        _request(images=[str(uuid4())] * 6),
        _request(stream=True),
    ],
)
def test_request_schema_rejects_invalid_shapes_and_non_asset_images(payload: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        SystemOneRequest.model_validate(payload)


def test_request_without_state_is_rejected_but_null_state_is_accepted() -> None:
    payload = _request()
    del payload["state"]
    with pytest.raises(ValidationError):
        SystemOneRequest.model_validate(payload)
    assert SystemOneRequest.model_validate(_request(state=None)).state is None


def test_openapi_documents_the_stateless_endpoint_and_its_error_contract() -> None:
    operation = create_schema_app().openapi()["paths"]["/api/systemone"]["post"]

    assert {"200", "401", "404", "422", "502", "504"} <= set(operation["responses"])
    assert "text/event-stream" not in operation["responses"]["200"].get("content", {})
    assert "not an OpenAI Chat Completions extension" in operation["description"]
