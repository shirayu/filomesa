"""Development-only startup composition used by the isolated app check launcher."""

from __future__ import annotations

import os
from collections.abc import Mapping
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import ProviderId

BROWSER_CHECK_ALLOW_ENV = "FILOMESA_BROWSER_CHECK_ALLOW"
NODE_ENV_ENV = "NODE_ENV"


class BrowserCheckFakeStartup(BaseModel):
    """Validated handoff from the local app check launcher to server startup."""

    model_config = ConfigDict(extra="forbid", strict=True)

    upstream_url: StrictStr = Field(min_length=1, max_length=512)
    provider_id: ProviderId
    reload_enabled: StrictBool = False


def validate_fake_startup(
    upstream_url: str,
    provider_id: ProviderId,
    *,
    reload_enabled: bool = False,
    environ: Mapping[str, str] | None = None,
) -> BrowserCheckFakeStartup:
    """Validate every dev-only condition before the server is started."""
    env = os.environ if environ is None else environ
    if env.get(NODE_ENV_ENV) != "development" or env.get(BROWSER_CHECK_ALLOW_ENV) != "1":
        raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "fake upstream is only allowed in development")
    if reload_enabled:
        raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "fake upstream cannot be used with --reload")

    try:
        parsed = urlsplit(upstream_url)
        port = parsed.port
    except ValueError as error:
        raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "fake upstream URL has an invalid port") from error
    if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"} or not port:
        raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "fake upstream URL must be an HTTP loopback URL")
    if parsed.path.rstrip("/") != "/v1" or parsed.query or parsed.fragment:
        raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "fake upstream URL must end at /v1")
    return BrowserCheckFakeStartup(
        upstream_url=upstream_url.rstrip("/"),
        provider_id=provider_id,
        reload_enabled=reload_enabled,
    )


__all__ = ["BROWSER_CHECK_ALLOW_ENV", "BrowserCheckFakeStartup", "validate_fake_startup"]
