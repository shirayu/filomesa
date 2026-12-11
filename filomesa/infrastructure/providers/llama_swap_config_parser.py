"""Parser for the narrow YAML result returned by llama-swap's config tool."""

from __future__ import annotations

import yaml
from pydantic import TypeAdapter

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.llama_swap_config import (
    LlamaSwapConfigReadback,
    LlamaSwapConfigValueState,
    LlamaSwapHealthCheckTimeout,
    LlamaSwapReadbackStatus,
    LlamaSwapReadbackUnavailableReason,
    LlamaSwapSendLoadingState,
)
from filomesa.infrastructure.config.provider_defaults import LLAMA_SWAP_HEALTH_CHECK_TIMEOUT_SECONDS

_DEFAULT_SEND_LOADING_STATE = False


def parse_yaml_text(text: str) -> dict[str, object]:
    """Extract and safely parse the YAML code block returned by the MCP tool."""
    _, opening, content = text.partition("```yaml")
    if not opening:
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "missing YAML block")
    yaml_content, closing, _ = content.partition("```")
    if not closing:
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "unterminated YAML block")
    try:
        payload = TypeAdapter(dict[str, object]).validate_python(yaml.safe_load(yaml_content))
    except (TypeError, ValueError, yaml.YAMLError) as error:
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "invalid YAML object") from error
    return payload


def build_readback(
    version: str | None,
    payload: dict[str, object],
) -> LlamaSwapConfigReadback:
    """Normalize the query result into the public typed contract."""
    health_value = payload.get("healthCheckTimeout")
    if health_value is None:
        health = LlamaSwapHealthCheckTimeout(
            state=LlamaSwapConfigValueState.UPSTREAM_DEFAULT,
            seconds=LLAMA_SWAP_HEALTH_CHECK_TIMEOUT_SECONDS,
        )
    elif isinstance(health_value, bool) or not isinstance(health_value, int) or health_value < 1:
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "invalid healthCheckTimeout")
    else:
        health = LlamaSwapHealthCheckTimeout(state=LlamaSwapConfigValueState.EXPLICIT, seconds=health_value)

    global_value = payload.get("sendLoadingState")
    if global_value is None:
        global_state = LlamaSwapSendLoadingState(
            state=LlamaSwapConfigValueState.UPSTREAM_DEFAULT,
            value=_DEFAULT_SEND_LOADING_STATE,
        )
    elif not isinstance(global_value, bool):
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "invalid sendLoadingState")
    else:
        global_state = LlamaSwapSendLoadingState(
            state=LlamaSwapConfigValueState.EXPLICIT,
            value=global_value,
        )

    return LlamaSwapConfigReadback(
        status=LlamaSwapReadbackStatus.AVAILABLE,
        version=version,
        health_check_timeout=health,
        global_send_loading_state=global_state,
        models=_normalize_models(payload.get("models"), global_state.value),
    )


def _normalize_models(
    value: object,
    global_value: bool | None,
) -> dict[str, LlamaSwapSendLoadingState]:
    entries = _model_entries(value)
    return {model_id: _normalize_model(config, global_value) for model_id, config in entries}


def _model_entries(value: object) -> list[tuple[str, dict[str, object]]]:
    if value is None:
        return []
    entries: list[tuple[str, dict[str, object]]]
    try:
        if isinstance(value, dict):
            mapping = TypeAdapter(dict[str, object]).validate_python(value)
            entries = [
                (model_id, TypeAdapter(dict[str, object]).validate_python(config))
                for model_id, config in mapping.items()
            ]
        elif isinstance(value, list):
            items = TypeAdapter(list[dict[str, object]]).validate_python(value)
            entries = []
            for item in items:
                model_id = item.get("id")
                if not isinstance(model_id, str):
                    raise AppException(ServerErrorCode.INTERNAL_ERROR, "model id is not a string")
                entries.append((model_id, item))
        else:
            raise AppException(ServerErrorCode.INTERNAL_ERROR, "models is not an object or list")
    except (TypeError, ValueError) as error:
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "invalid model entries") from error
    if any(not model_id.strip() for model_id, _ in entries) or len({model_id for model_id, _ in entries}) != len(
        entries
    ):
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "model ids are not unique non-blank strings")
    return entries


def _normalize_model(
    config: dict[str, object],
    global_value: bool | None,
) -> LlamaSwapSendLoadingState:
    override = config.get("sendLoadingState")
    if override is None:
        return LlamaSwapSendLoadingState(
            state=LlamaSwapConfigValueState.INHERITED,
            value=global_value,
            source="global_send_loading_state",
        )
    if not isinstance(override, bool):
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "invalid model sendLoadingState")
    return LlamaSwapSendLoadingState(state=LlamaSwapConfigValueState.EXPLICIT, value=override)


def unavailable(
    reason: LlamaSwapReadbackUnavailableReason,
    *,
    version: str | None = None,
) -> LlamaSwapConfigReadback:
    """Build an unavailable result without exposing upstream payloads."""
    return LlamaSwapConfigReadback(
        status=LlamaSwapReadbackStatus.UNAVAILABLE,
        reason=reason,
        version=version,
        health_check_timeout=LlamaSwapHealthCheckTimeout(state=LlamaSwapConfigValueState.UNAVAILABLE),
        global_send_loading_state=LlamaSwapSendLoadingState(state=LlamaSwapConfigValueState.UNAVAILABLE),
    )
