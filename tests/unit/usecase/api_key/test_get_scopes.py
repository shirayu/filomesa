"""Tests for GetApiKeyScopesUseCase."""

import pytest

from filomesa.infrastructure.database.models import UserRole
from filomesa.usecase.api_key.get_scopes import (
    GetApiKeyScopesUseCase,
    GetApiKeyScopesUseCaseRequest,
    GetApiKeyScopesUseCaseResponse,
)


class TestGetApiKeyScopesUseCase:
    """Test cases for GetApiKeyScopesUseCase."""

    @pytest.fixture
    def use_case(self) -> GetApiKeyScopesUseCase:
        """Create GetApiKeyScopesUseCase instance."""
        return GetApiKeyScopesUseCase()

    @pytest.mark.asyncio
    async def test_get_api_key_scopes_success(self, use_case: GetApiKeyScopesUseCase) -> None:
        """Test successful API key scopes retrieval."""
        # Setup
        request = GetApiKeyScopesUseCaseRequest()

        # Execute
        result: GetApiKeyScopesUseCaseResponse = await use_case.execute(request)

        # Verify
        assert isinstance(result, GetApiKeyScopesUseCaseResponse)
        assert isinstance(result.scopes, list)
        assert len(result.scopes) == len(UserRole)

        # Check all UserRole values are present
        expected_scopes = set(UserRole)
        actual_scopes = set(result.scopes)
        assert actual_scopes == expected_scopes

        # Check specific roles are included
        assert UserRole.USER in result.scopes
        assert UserRole.ADMIN in result.scopes

    @pytest.mark.asyncio
    async def test_get_api_key_scopes_consistent_results(self, use_case: GetApiKeyScopesUseCase) -> None:
        """Test that multiple calls return consistent results."""
        # Setup
        request = GetApiKeyScopesUseCaseRequest()

        # Execute multiple times
        result1 = await use_case.execute(request)
        result2 = await use_case.execute(request)
        result3 = await use_case.execute(request)

        # Verify consistency
        assert result1.scopes == result2.scopes == result3.scopes
        assert len(result1.scopes) == len(result2.scopes) == len(result3.scopes)

        # Verify each result has the same content
        for result in [result1, result2, result3]:
            assert UserRole.USER in result.scopes
            assert UserRole.ADMIN in result.scopes

    @pytest.mark.asyncio
    async def test_get_api_key_scopes_immutability(self, use_case: GetApiKeyScopesUseCase) -> None:
        """Test that the scopes list is properly isolated between calls."""
        # Setup
        request = GetApiKeyScopesUseCaseRequest()

        # Execute
        result1 = await use_case.execute(request)
        result2 = await use_case.execute(request)

        # Modify result1's scopes list
        original_length = len(result1.scopes)
        result1.scopes.append(UserRole.USER)  # Add duplicate

        # Verify result2 is not affected
        assert len(result2.scopes) == original_length
        assert len(result1.scopes) == original_length + 1

        # Execute another call to ensure it's still clean
        result3 = await use_case.execute(request)
        assert len(result3.scopes) == original_length
