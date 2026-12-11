"""Contract for provider-local and wire model metadata values."""

from datetime import UTC, datetime, timedelta

from filomesa.domain.value_objects.chat_request import ChatStreamRequest
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.infrastructure.providers.streaming_metadata import build_early_metadata


def test_streaming_metadata_uses_wire_model_reference() -> None:
    """Provider payload and generation metadata use distinct model values."""
    request = ChatStreamRequest(
        model="gpt-4o",
        model_reference="openai/gpt-4o",
        messages=[],
    )
    started_at = datetime.now(UTC)

    frame = build_early_metadata(
        request=request,
        generation_started_at=started_at,
        first_token_time=started_at + timedelta(milliseconds=1),
        prompt_length=0,
        prefix_length=None,
        prompt_tokens=None,
        actual_seed=None,
    )

    assert frame.generation_request is not None
    assert frame.generation_request.model == "openai/gpt-4o"
    assert request.model == "gpt-4o"


def test_streaming_metadata_captures_provider_options_exactly() -> None:
    options = ProviderRequestOptions.model_validate(
        {"chat_template_kwargs": {"template": "x" * 2048, "items": ["a" * 512, "b"]}}
    )
    request = ChatStreamRequest(model="gpt-4o", messages=[], provider_request_options=options)
    started_at = datetime.now(UTC)

    frame = build_early_metadata(
        request=request,
        generation_started_at=started_at,
        first_token_time=started_at + timedelta(milliseconds=1),
        prompt_length=0,
        prefix_length=None,
        prompt_tokens=None,
        actual_seed=None,
    )

    assert frame.generation_request is not None
    assert frame.generation_request.provider_request_options == options
