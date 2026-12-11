from filomesa.presentation.cli.sse import _join_data_lines, iter_sse_messages


class StubResponse:
    def __init__(self, lines: list[bytes]) -> None:
        self._lines = lines

    def __enter__(self) -> StubResponse:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        del exc_type, exc, tb

    def __iter__(self):
        return iter(self._lines)


def test_iter_sse_messages_ignores_events_without_data_lines() -> None:
    """Blank event blocks without data should be ignored."""
    response = StubResponse([b"event: ping\n", b"\n"])

    assert list(iter_sse_messages(response)) == []


def test_iter_sse_messages_ignores_trailing_non_data_lines() -> None:
    """Trailing non-data lines should not emit a message."""
    response = StubResponse([b"event: ping\n"])

    assert list(iter_sse_messages(response)) == []


def test_iter_sse_messages_yields_trailing_data_without_blank_separator() -> None:
    """A final data line should still be emitted without a trailing blank line."""
    response = StubResponse([b"data: final\n"])

    assert list(iter_sse_messages(response)) == ["final"]


def test_join_data_lines_returns_none_for_empty_input() -> None:
    """Empty event buffers should not emit messages."""
    assert _join_data_lines([]) is None


def test_join_data_lines_returns_none_when_no_data_prefix_exists() -> None:
    """Only data-prefixed lines should produce a message."""
    assert _join_data_lines(["event: ping"]) is None
