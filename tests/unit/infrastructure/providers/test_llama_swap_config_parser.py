"""Tests for llama-swap configuration YAML normalization."""

from __future__ import annotations

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.llama_swap_config import (
    LlamaSwapConfigValueState,
)
from filomesa.infrastructure.providers.llama_swap_config_parser import (
    build_readback,
    parse_yaml_text,
)


def _yaml(body: str) -> str:
    return f"```yaml\n{body}```"


def test_parse_yaml_text_returns_payload_payload() -> None:
    assert parse_yaml_text(_yaml("healthCheckTimeout: 30\n")) == {"healthCheckTimeout": 30}


def test_parse_yaml_text_rejects_unterminated_block() -> None:
    with pytest.raises(AppException, match="unterminated YAML block"):
        parse_yaml_text("```yaml\nhealthCheckTimeout: 30\n")


def test_parse_yaml_text_rejects_invalid_yaml() -> None:
    with pytest.raises(AppException, match="invalid YAML object"):
        parse_yaml_text(_yaml("healthCheckTimeout: [\n"))


def test_parse_yaml_text_rejects_non_mapping_payload() -> None:
    with pytest.raises(AppException, match="invalid YAML object"):
        parse_yaml_text("```yaml\n- a\n```")


def test_build_readback_uses_upstream_defaults_and_empty_models() -> None:
    result = build_readback("v263", {})

    assert result.health_check_timeout.state is LlamaSwapConfigValueState.UPSTREAM_DEFAULT
    assert result.health_check_timeout.seconds == 120
    assert result.global_send_loading_state.state is LlamaSwapConfigValueState.UPSTREAM_DEFAULT
    assert result.global_send_loading_state.value is False
    assert result.models == {}


@pytest.mark.parametrize(
    "health_value",
    [False, 0],
)
def test_build_readback_rejects_invalid_health_timeout(health_value: object) -> None:
    with pytest.raises(AppException, match="invalid healthCheckTimeout"):
        build_readback("v263", {"healthCheckTimeout": health_value})


def test_build_readback_rejects_invalid_global_send_loading_state() -> None:
    with pytest.raises(AppException, match="invalid sendLoadingState"):
        build_readback("v263", {"sendLoadingState": "true"})


def test_build_readback_rejects_non_string_model_id() -> None:
    with pytest.raises(AppException, match="model id is not a string"):
        build_readback("v263", {"models": [{"id": 42}]})


def test_build_readback_rejects_invalid_model_entries() -> None:
    with pytest.raises(AppException, match="invalid model entries"):
        build_readback("v263", {"models": ["not-an-object"]})


def test_build_readback_rejects_non_object_or_list_models() -> None:
    with pytest.raises(AppException, match="models is not an object or list"):
        build_readback("v263", {"models": "not-models"})


@pytest.mark.parametrize(
    "models",
    [
        [{"id": " "}],
        [{"id": "same"}, {"id": "same"}],
    ],
)
def test_build_readback_rejects_blank_or_duplicate_model_ids(models: list[dict[str, object]]) -> None:
    with pytest.raises(AppException, match="model ids are not unique non-blank strings"):
        build_readback("v263", {"models": models})


def test_build_readback_rejects_invalid_model_override() -> None:
    with pytest.raises(AppException, match="invalid model sendLoadingState"):
        build_readback("v263", {"models": {"qwen": {"sendLoadingState": "false"}}})
