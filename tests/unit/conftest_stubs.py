"""Shared stub fixtures for unit tests.

This module provides pre-configured stub fixtures that can be shared
across all unit tests to eliminate Pyright reportUnknownMemberType warnings.
"""

import pytest

from .stubs.unit_of_work import StubUnitOfWork


@pytest.fixture
def stub_uow() -> StubUnitOfWork:
    """Create a fresh StubUnitOfWork instance for testing.

    This fixture provides a fully functional in-memory Unit of Work
    with all implemented repository stubs.
    """
    return StubUnitOfWork()
