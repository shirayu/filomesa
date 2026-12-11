"""Render the media cleanup frontend contract."""

import json

from filomesa.domain.value_objects.media_constraints import AUDIO_MIME_TO_PROVIDER_FORMAT
from filomesa.presentation.constants import APIPrefix, APIRoute
from filomesa.usecase.media.inventory_models import MAX_PENDING_DELETE_KEYS


def _render_ts_literal(value: object) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True)


def render_media_cleanup_contracts() -> list[str]:
    """Render media cleanup endpoint and audio provider format contracts."""
    pending_delete_endpoint = f"{APIPrefix.API}/media{APIRoute.MEDIA_PENDING_DELETE}"
    media_content_endpoint = f"{APIPrefix.API}/media{APIRoute.MEDIA_CONTENT}"
    return [
        f"export const MEDIA_PENDING_DELETE_ENDPOINT = {_render_ts_literal(pending_delete_endpoint)} as const;",
        f"export const MEDIA_CONTENT_ENDPOINT_TEMPLATE = {_render_ts_literal(media_content_endpoint)} as const;",
        f"export const MAX_PENDING_DELETE_KEYS = {MAX_PENDING_DELETE_KEYS} as const;",
        "",
        "export const AUDIO_PROVIDER_FORMAT_BY_MIME = {",
        *[f'  "{mime}": "{provider_format}",' for mime, provider_format in AUDIO_MIME_TO_PROVIDER_FORMAT.items()],
        "} as const satisfies Record<string, string>;",
        "",
    ]
