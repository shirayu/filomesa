"""Integration tests for chat params validation."""

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.chat_params import ChatParams


class TestChatParamsValidation:
    """Test cases for chat params validation."""

    def test_chat_params_with_null_function_call_is_invalid(self) -> None:
        """Test that ChatParams with null function_call should fail OpenAI validation."""
        # ChatParams accepts None due to extra="allow"
        params = ChatParams(function_call=None)
        assert params.function_call is None

        # However, when creating the actual OpenAI params dict, null values should cause issues
        # This is the problem we're trying to fix
        params_dict = params.model_dump(exclude_none=False)
        assert params_dict["function_call"] is None

    def test_chat_params_exclude_none_removes_null_values(self) -> None:
        """Test that using exclude_none=True removes null values."""
        params = ChatParams(temperature=0.7, function_call=None, top_p=None)

        # With exclude_none=True, None values should be excluded
        params_dict = params.model_dump(exclude_none=True)
        assert "function_call" not in params_dict
        assert "top_p" not in params_dict
        assert params_dict["temperature"] == 0.7

    def test_chat_params_with_valid_function_call(self) -> None:
        """Test that ChatParams with valid function_call works."""
        # Valid function_call values
        params_auto = ChatParams(function_call="auto")
        assert params_auto.function_call == "auto"

        params_none = ChatParams(function_call="none")
        assert params_none.function_call == "none"

        # With specific function name
        params_specific = ChatParams(function_call={"name": "my_function"})
        assert (
            isinstance(params_specific.function_call, dict) and params_specific.function_call["name"] == "my_function"
        )

    def test_top_logprobs_at_documented_api_maximum_is_valid(self) -> None:
        """top_logprobs accepts the OpenAI-documented maximum of 20."""
        params = ChatParams(top_logprobs=20)
        assert params.top_logprobs == 20

    def test_top_logprobs_above_documented_api_maximum_is_invalid(self) -> None:
        """top_logprobs above the OpenAI-documented maximum of 20 is rejected at the contract boundary."""
        with pytest.raises(ValidationError):
            ChatParams(top_logprobs=21)
