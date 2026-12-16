"""Read and normalize the narrow llama.cpp `/props` reasoning contract."""

import asyncio
from typing import Final

import httpx2
from pydantic import StrictStr, TypeAdapter, ValidationError

from filomesa.infrastructure.config.provider_defaults import LLAMA_CPP_PROPS_TIMEOUT_SECONDS
from filomesa.infrastructure.logging import get_logger

logger = get_logger(__name__)

_RAW_OBJECT_ADAPTER: Final[TypeAdapter[dict[str, object]]] = TypeAdapter(dict[str, object])
_RAW_STRING_LIST_ADAPTER: Final[TypeAdapter[list[StrictStr]]] = TypeAdapter(list[StrictStr])


class LlamaCppPropsClient:
    """Best-effort client for direct llama.cpp template capabilities."""

    def __init__(
        self,
        url: str | None,
        httpx_client: httpx2.AsyncClient | None,
        api_key: str | None,
    ) -> None:
        self.url = url
        self._httpx_client = httpx_client
        self._api_key = api_key

    async def get_reasoning_efforts(self) -> list[str] | None:
        """Return accepted template levels, or None when the optional endpoint is unavailable."""
        if self.url is None or self._httpx_client is None:
            return None
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else None
        try:
            response = await self._httpx_client.get(
                self.url,
                headers=headers,
                timeout=httpx2.Timeout(
                    connect=LLAMA_CPP_PROPS_TIMEOUT_SECONDS,
                    read=LLAMA_CPP_PROPS_TIMEOUT_SECONDS,
                    write=LLAMA_CPP_PROPS_TIMEOUT_SECONDS,
                    pool=LLAMA_CPP_PROPS_TIMEOUT_SECONDS,
                ),
            )
            response.raise_for_status()
            return reasoning_efforts_from_props(response.json())
        except asyncio.CancelledError:
            raise
        except Exception as error:
            logger.debug("Unable to read llama.cpp template capabilities: %s", type(error).__name__)
            return None


def reasoning_efforts_from_props(payload: object) -> list[str] | None:
    """Return template-accepted effort values, or None when props cannot declare them."""
    try:
        props = _RAW_OBJECT_ADAPTER.validate_python(payload)
        raw_caps = _RAW_OBJECT_ADAPTER.validate_python(props.get("chat_template_caps"))
        levels = _RAW_STRING_LIST_ADAPTER.validate_python(raw_caps.get("reasoning_effort_levels"))
        rejected_value = raw_caps.get("reasoning_effort_rejected", [])
        rejected = _RAW_STRING_LIST_ADAPTER.validate_python(rejected_value)
    except ValidationError:
        return None

    rejected_set = set(rejected)
    return [level for level in levels if level not in rejected_set]
