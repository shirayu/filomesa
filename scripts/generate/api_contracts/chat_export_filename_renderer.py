"""Render the frontend chat export filename contract."""

from __future__ import annotations

import json

from filomesa.presentation import constants as presentation_constants


def render_chat_export_filename_contract() -> list[str]:
    fields = (
        ("prefix", presentation_constants.CHAT_EXPORT_FILENAME_PREFIX),
        ("dateSeparator", presentation_constants.CHAT_EXPORT_FILENAME_DATE_SEPARATOR),
        ("dateTimeSeparator", presentation_constants.CHAT_EXPORT_FILENAME_DATETIME_SEPARATOR),
        ("timeSeparator", presentation_constants.CHAT_EXPORT_FILENAME_TIME_SEPARATOR),
        ("precision", presentation_constants.CHAT_EXPORT_FILENAME_PRECISION.value),
        ("suffix", presentation_constants.CHAT_EXPORT_FILENAME_SUFFIX),
    )
    return [
        "export const CHAT_EXPORT_FILENAME_CONTRACT = {",
        *(f"  {key}: {json.dumps(value, ensure_ascii=True, sort_keys=True)}," for key, value in fields),
        "} as const;",
        "export type ChatExportFilenameContract = typeof CHAT_EXPORT_FILENAME_CONTRACT;",
        "",
    ]
