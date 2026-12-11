"""Helper utilities for test stubs."""

from typing import Any


class CallTracker:
    """Type-safe call tracking helper for stub methods."""

    def __init__(self) -> None:
        self.calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        self.call_count: int = 0

    def record(self, *args: Any, **kwargs: Any) -> None:
        """Record a method call."""
        self.calls.append((args, kwargs))
        self.call_count += 1

    def assert_called_once(self) -> None:
        """Assert that the method was called exactly once."""
        assert self.call_count == 1, f"Expected 1 call, got {self.call_count}"

    def assert_called_once_with(self, *args: Any, **kwargs: Any) -> None:
        """Assert that the method was called exactly once with specific arguments."""
        assert self.call_count == 1, f"Expected 1 call, got {self.call_count}"
        assert self.calls[0] == (args, kwargs), f"Call args mismatch: expected {(args, kwargs)}, got {self.calls[0]}"

    def assert_awaited_once_with(self, *args: Any, **kwargs: Any) -> None:
        """Alias for assert_called_once_with for async methods."""
        self.assert_called_once_with(*args, **kwargs)

    def assert_not_called(self) -> None:
        """Assert that the method was not called."""
        assert self.call_count == 0, f"Expected 0 calls, got {self.call_count}"

    def get_last_call_args(self) -> tuple[tuple[Any, ...], dict[str, Any]]:
        """Get the arguments of the last call."""
        if not self.calls:
            raise AssertionError("No calls recorded")
        return self.calls[-1]
