from collections.abc import Iterator
from typing import Any


def iter_sse_messages(response: Any) -> Iterator[str]:
    """Yield `data:` messages from an SSE HTTP response."""
    with response:
        event_lines: list[str] = []
        for raw_line in response:
            line = raw_line.decode("utf-8").strip()
            if not line:
                message = _join_data_lines(event_lines)
                if message is not None:
                    yield message
                event_lines = []
                continue
            event_lines.append(line)

        message = _join_data_lines(event_lines)
        if message is not None:
            yield message


def _join_data_lines(event_lines: list[str]) -> str | None:
    if not event_lines:
        return None

    data_lines = [item[5:].lstrip() for item in event_lines if item.startswith("data:")]
    if not data_lines:
        return None
    return "\n".join(data_lines)
