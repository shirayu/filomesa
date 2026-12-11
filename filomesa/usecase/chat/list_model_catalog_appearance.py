"""Provider appearance construction for the model management catalog."""

from __future__ import annotations

from filomesa.domain.services.litellm_context_catalog import LiteLLMContextCatalogLookup
from filomesa.domain.value_objects.identifiers import (
    ModelAnnotationKey,
    ProviderId,
    ProviderModelId,
    TokenCount,
)
from filomesa.domain.value_objects.model_catalog import ProviderAppearance
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_identity import build_model_annotation_key, build_model_match_key
from filomesa.domain.value_objects.model_metadata import (
    InputLimitSource,
    resolve_context_window_tokens,
    resolve_input_limit_tokens,
)
from filomesa.domain.value_objects.model_selector_settings import ModelSelectorSettings
from filomesa.domain.value_objects.provider_model import ProviderModel
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.usecase.chat.chat_parameter_signals import extract_chat_parameter_signals
from filomesa.usecase.chat.model_capability_signals import (
    extract_provider_model_attributes,
    resolve_model_capability_resolution_for_model,
)


async def build_provider_appearance(
    *,
    provider_id: ProviderId,
    provider_name: str | None,
    provider_type: ProviderType | None,
    supports_management: bool,
    catalog_eligible: bool,
    litellm_catalog: LiteLLMContextCatalogLookup | None,
    model_selector_settings: ModelSelectorSettings,
    model: ProviderModel,
) -> tuple[ModelAnnotationKey, ProviderAppearance]:
    """Build one catalog appearance with provider-first capability resolution."""
    provider_local_id: ProviderModelId = model.id
    wire_model_id = ModelIdentifier.from_provider_model_id(provider_id, provider_local_id).to_wire_value()
    model_match_key = build_model_match_key(wire_model_id)
    capability_resolution = await resolve_model_capability_resolution_for_model(
        model,
        provider_local_id=provider_local_id,
        catalog_eligible=catalog_eligible,
        litellm_catalog=litellm_catalog,
    )
    attributes = extract_provider_model_attributes(model)
    recommended_chat_params = extract_chat_parameter_signals(model)
    context_window_tokens, context_window_source = resolve_context_window_tokens(
        wire_model_id=wire_model_id,
        provider_context_length=getattr(model, "context_length", None),
        configured_overrides=model_selector_settings.context_window_override_map(),
    )
    input_limit_tokens: TokenCount | None = None
    input_limit_source: InputLimitSource | None = None
    if context_window_tokens is None and catalog_eligible and litellm_catalog is not None:
        input_limit_tokens, input_limit_source = resolve_input_limit_tokens(
            litellm_catalog_max_input_tokens=await litellm_catalog.get_max_input_tokens(provider_local_id),
        )
    return (
        build_model_annotation_key(wire_model_id),
        ProviderAppearance(
            provider_id=provider_id,
            provider_name=provider_name,
            provider_type=provider_type,
            wire_model_id=wire_model_id,
            provider_local_id=provider_local_id,
            available=True,
            running=False,
            supports_management=supports_management,
            capabilities=capability_resolution.capabilities,
            model_family=attributes.model_family,
            estimated_vram_bytes=attributes.estimated_vram_bytes,
            file_size_bytes=attributes.file_size_bytes,
            context_window_tokens=context_window_tokens,
            context_window_source=context_window_source,
            input_limit_tokens=input_limit_tokens,
            input_limit_source=input_limit_source,
            model_match_key=model_match_key,
            recommended_chat_params=recommended_chat_params,
        ),
    )


__all__ = ["build_provider_appearance"]
