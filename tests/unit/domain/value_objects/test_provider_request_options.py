"""Provider request option validation and omission contract tests."""

import pytest
from pydantic import ValidationError

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.provider_options import ChatTemplateKwargs, ProviderRequestOptions


def test_declared_model_specific_options_accept_closed_generic_values() -> None:
    options = ProviderRequestOptions.model_validate(
        {
            "chat_template_kwargs": {
                "custom_mode": "Fast",
                "sampling": 0.25,
                "enabled": True,
                "candidate_modes": ["Fast", "Careful"],
                "glossary": [
                    {"source": "cat", "target": "neko"},
                    {"source": "dog", "target": "inu"},
                ],
            }
        }
    )

    assert options.chat_template_kwargs.model_dump() == {
        "custom_mode": "Fast",
        "sampling": 0.25,
        "enabled": True,
        "candidate_modes": ["Fast", "Careful"],
        "glossary": [
            {"source": "cat", "target": "neko"},
            {"source": "dog", "target": "inu"},
        ],
    }


def test_empty_values_are_omitted_recursively() -> None:
    options = ProviderRequestOptions.model_validate(
        {
            "chat_template_kwargs": {
                "nothing": None,
                "blank": "",
                "source_lang": "",
                "empty_list": [],
                "terms": [None, "", "kept"],
                "rows": [{"source": "cat", "target": "neko"}, {"source": "", "target": None}, {}],
            }
        }
    )

    assert options.chat_template_kwargs.model_dump() == {
        "terms": ["kept"],
        "rows": [{"source": "cat", "target": "neko"}],
    }


@pytest.mark.parametrize(
    "kwargs",
    [
        {"": "value"},
        {"   ": "value"},
        {"nested": {"object": "value"}},
        {"nested": ["value", ["nested"]]},
        {"rows": [{"field": {"nested": "value"}}]},
        {"rows": [{"field": ["nested"]}]},
        {"non_finite": float("nan")},
    ],
)
def test_invalid_generic_option_shapes_are_rejected(kwargs: dict[str, object]) -> None:
    with pytest.raises((AppException, ValidationError)):
        ProviderRequestOptions.model_validate({"chat_template_kwargs": kwargs})


def test_object_rows_reject_non_string_keys() -> None:
    with pytest.raises(AppException, match="provider option object keys must be strings"):
        ProviderRequestOptions.model_validate({"chat_template_kwargs": {"rows": [{1: "value"}]}})


def test_generated_option_key_schema_rejects_empty_and_whitespace_only_keys() -> None:
    schema = ChatTemplateKwargs.model_json_schema()

    assert schema["propertyNames"] == {"minLength": 1, "pattern": r"\S"}


def test_model_specific_values_are_not_normalized_or_given_special_semantics() -> None:
    options = ProviderRequestOptions.model_validate(
        {
            "chat_template_kwargs": {
                "source_lang": " EN ",
                "target_lang": "auto",
                "form": "default",
                "glossary": "source => target",
            }
        }
    )

    assert options.chat_template_kwargs.model_dump() == {
        "source_lang": " EN ",
        "target_lang": "auto",
        "form": "default",
        "glossary": "source => target",
    }


def test_empty_chat_template_kwargs_is_valid_and_serializes_empty() -> None:
    options = ProviderRequestOptions.model_validate({"chat_template_kwargs": {}})

    assert options.chat_template_kwargs.model_dump(exclude_none=True) == {}


def test_non_mapping_chat_template_kwargs_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ProviderRequestOptions.model_validate({"chat_template_kwargs": "target_lang=en"})
