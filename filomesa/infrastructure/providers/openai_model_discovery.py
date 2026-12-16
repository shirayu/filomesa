"""Model-list retrieval and provider-neutral capability projection."""

import asyncio

from openai import AsyncOpenAI

from filomesa.domain.value_objects.provider_model import ProviderModel
from filomesa.infrastructure.providers.llama_cpp_props import LlamaCppPropsClient


async def discover_provider_models(
    openai_client: AsyncOpenAI,
    llama_cpp_props_client: LlamaCppPropsClient,
) -> list[ProviderModel]:
    """Fetch model rows and optional llama.cpp props concurrently, then project known capabilities."""
    models_client = openai_client.with_options(max_retries=0)
    models_list, props_efforts = await asyncio.gather(
        models_client.models.list(), llama_cpp_props_client.get_reasoning_efforts()
    )
    models = [ProviderModel.model_validate(model.model_dump()) for model in models_list.data]
    if props_efforts is None:
        return models
    return [model.model_copy(update={"reasoning": {"supported_efforts": props_efforts}}) for model in models]
