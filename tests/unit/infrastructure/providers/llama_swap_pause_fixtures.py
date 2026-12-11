"""Pause fixtures transcribed from llama-swap v268+ sources.

Sources: ``internal/server/apigroup.go`` (``pauseChanged`` envelope, ``Data`` is the JSON
text of ``{"paused": bool}``), ``internal/server/pause.go`` (``serveLocal`` rejects local
requests while paused), ``internal/swaputil/http.go`` (``SendResponse`` picks the body
format from ``Accept``) and ``internal/swaputil/httperror.go`` (JSON envelope shape).
These are independent literals; nothing here is derived from the code under test.
"""

from __future__ import annotations

import json

PAUSED_MESSAGE = "all inference is paused"


def pause_changed_line(paused: object) -> str:
    inner = json.dumps({"paused": paused})
    return "data: " + json.dumps({"type": "pauseChanged", "data": inner})


# Body for Accept values containing neither text/plain nor text/html (the adapter's JSON case).
PAUSED_JSON_BODY: dict[str, object] = {
    "src": "llama-swap",
    "error": {"message": PAUSED_MESSAGE, "type": "server_error", "code": "service_unavailable"},
}
# Body for Accept: text/plain, and for Accept: text/html. Not parseable as the JSON envelope.
PAUSED_TEXT_BODY = "llama-swap: all inference is paused"
PAUSED_HTML_BODY = "<html><body><h1>llama-swap</h1><p>all inference is paused</p></body></html>"
# A 503 from another cause with the same envelope shape.
OTHER_503_JSON_BODY: dict[str, object] = {
    "src": "llama-swap",
    "error": {"message": "upstream is overloaded", "type": "server_error", "code": "service_unavailable"},
}
