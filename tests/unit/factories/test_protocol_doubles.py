"""Contract tests for typed backend test doubles."""

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from tests.factories import make_typed_double


@pytest.mark.asyncio
async def test_typed_double_preserves_async_protocol_methods() -> None:
    double = make_typed_double(UnitOfWorkInterface)

    await double.commit()

    assert isinstance(double.commit, AsyncMock)
    double.commit.assert_awaited_once_with()


def test_typed_double_applies_fixture_attributes() -> None:
    marker = uuid4()

    double = make_typed_double(User, id=marker)

    assert double.id is marker
