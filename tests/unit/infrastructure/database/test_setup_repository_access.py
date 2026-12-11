"""Tests for setup repository capability boundaries."""

import pytest

from filomesa.infrastructure.database.setup_repository_access import SetupRepositoryAccessMixin


class _Repositories:
    setup_claim_status = object()
    setup_completion = object()


class _Access(SetupRepositoryAccessMixin):
    _repos = _Repositories()


def test_setup_status_and_completion_are_exposed_but_claim_issuance_is_operator_only() -> None:
    access = _Access()
    assert access.setup_claim_status is _Repositories.setup_claim_status
    assert access.setup_completion is _Repositories.setup_completion
    with pytest.raises(Exception, match="operator composition root"):
        _ = access.setup_claim_issuer
