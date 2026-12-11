"""Literal expected-value table for composer chat-parameter metadata normalization."""

import pytest

from filomesa.domain.value_objects.chat_params import RecommendedChatParams
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.usecase.chat.chat_parameter_signals import extract_chat_parameter_signals


def _model(**extensions: object) -> Model:
    model = Model(id="local/model-a", created=0, object="model", owned_by="test")
    return model.model_copy(update=extensions) if extensions else model


def test_missing_llamaswap_metadata_yields_no_recommended_params() -> None:
    recommended = extract_chat_parameter_signals(_model())

    assert recommended is None


def test_all_valid_recommended_params_are_normalized() -> None:
    recommended = extract_chat_parameter_signals(
        _model(
            meta={
                "llamaswap": {
                    "recommended_temperature": 0.7,
                    "recommended_top_p": 0.9,
                    "recommended_frequency_penalty": 0.1,
                    "recommended_presence_penalty": -0.1,
                    "recommended_max_completion_tokens": 512,
                    "recommended_seed": 42,
                }
            }
        )
    )

    assert recommended == RecommendedChatParams(
        temperature=0.7,
        top_p=0.9,
        frequency_penalty=0.1,
        presence_penalty=-0.1,
        max_completion_tokens=512,
        seed=42,
    )


@pytest.mark.parametrize(
    "recommended",
    [
        {"recommended_temperature": 3.0},  # out of range
        {"recommended_temperature": -1.0},  # out of range
        {"recommended_temperature": True},  # bool must not coerce to float
        {"recommended_temperature": float("nan")},  # NaN rejected
        {"recommended_temperature": float("inf")},  # Infinity rejected
        {"recommended_temperature": "0.7"},  # wrong type
        {"recommended_max_completion_tokens": 0},  # below minimum
        {"recommended_max_completion_tokens": True},  # bool must not coerce to int
        {"recommended_max_completion_tokens": 1.5},  # wrong type
        {"recommended_seed": 1.5},  # wrong type
        {"recommended_seed": False},  # bool must not coerce to int
    ],
)
def test_single_invalid_recommended_field_normalizes_to_absent(recommended: dict[str, object]) -> None:
    result = extract_chat_parameter_signals(_model(meta={"llamaswap": recommended}))

    assert result is None


def test_one_invalid_recommended_field_does_not_drop_other_valid_fields() -> None:
    recommended = extract_chat_parameter_signals(
        _model(
            meta={
                "llamaswap": {
                    "recommended_temperature": 3.0,
                    "recommended_top_p": 0.5,
                }
            }
        )
    )

    assert recommended == RecommendedChatParams(top_p=0.5)
