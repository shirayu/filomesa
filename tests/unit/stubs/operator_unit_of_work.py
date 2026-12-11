"""Unit-of-work stub access for operator-only repositories."""

from typing import Any


class OperatorUnitOfWorkStubMixin:
    """Expose operator-only repository placeholders that tests may replace."""

    _setup_claim_issuer: Any
    operator_password_reset_stub: Any = None

    @property
    def setup_claim_issuer(self) -> Any:
        """Get the unused setup claim issuer repository placeholder."""
        return self._setup_claim_issuer

    @property
    def operator_password_reset(self) -> Any:
        """Get the unused operator password reset repository placeholder."""
        return self.operator_password_reset_stub if self.operator_password_reset_stub is not None else object()
