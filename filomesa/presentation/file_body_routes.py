"""Routes that receive file bodies and therefore may carry the large application body cap."""

from typing import Final

from filomesa.presentation.constants import MEDIA_API_PREFIX, APIRoute
from filomesa.presentation.runtime_contract import RUNTIME_ENDPOINT_INVENTORY, RuntimeEndpointId

_IMPORT_ZIP_PATH: Final[str] = next(
    endpoint.path_template
    for endpoint in RUNTIME_ENDPOINT_INVENTORY
    if endpoint.endpoint_id is RuntimeEndpointId.SESSION_IMPORT_ZIP
)
_TEMPORARY_IMPORT_ZIP_PATH: Final[str] = next(
    endpoint.path_template
    for endpoint in RUNTIME_ENDPOINT_INVENTORY
    if endpoint.endpoint_id is RuntimeEndpointId.SESSION_IMPORT_ZIP_TEMPORARY
)

# A route that is not listed here receives the small default cap, so a new route never gains a large cap silently.
FILE_BODY_PATHS: Final[frozenset[str]] = frozenset(
    {
        f"{MEDIA_API_PREFIX}{APIRoute.MEDIA_UPLOADS}",
        _IMPORT_ZIP_PATH,
        _TEMPORARY_IMPORT_ZIP_PATH,
    }
)
