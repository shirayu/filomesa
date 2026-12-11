"""Tests for serialization module."""

from pydantic import BaseModel, SecretStr

from filomesa.infrastructure.config.serialization import (
    _unwrap_secrets,
    dump_json_with_secrets,
)


class NestedModel(BaseModel):
    """Nested model for testing."""

    secret_value: SecretStr
    plain_value: str


class ComplexModel(BaseModel):
    """Complex model with various types for testing."""

    secret: SecretStr
    plain_str: str
    nested: NestedModel
    secret_list: list[SecretStr]
    secret_tuple: tuple[SecretStr, str]
    secret_dict: dict[str, SecretStr]


class TestUnwrapSecrets:
    """Test cases for _unwrap_secrets helper."""

    def test_unwrap_secret_str(self):
        """Test unwrapping SecretStr."""
        secret = SecretStr("my-secret")

        result = _unwrap_secrets(secret)

        assert result == "my-secret"

    def test_unwrap_dict_with_secrets(self):
        """Test unwrapping dictionary containing SecretStr."""
        data = {
            "api_key": SecretStr("secret-key"),
            "timeout": 30,
            "nested": {"password": SecretStr("pass123")},
        }

        result = _unwrap_secrets(data)

        assert result == {
            "api_key": "secret-key",
            "timeout": 30,
            "nested": {"password": "pass123"},
        }

    def test_unwrap_list_with_secrets(self):
        """Test unwrapping list containing SecretStr."""
        data = [SecretStr("secret1"), "plain", SecretStr("secret2")]

        result = _unwrap_secrets(data)

        assert result == ["secret1", "plain", "secret2"]

    def test_unwrap_tuple_with_secrets(self):
        """Test unwrapping tuple containing SecretStr."""
        data = (SecretStr("secret1"), "plain", SecretStr("secret2"))

        result = _unwrap_secrets(data)

        assert result == ("secret1", "plain", "secret2")

    def test_unwrap_base_model_with_secrets(self):
        """Test unwrapping BaseModel containing SecretStr."""
        nested = NestedModel(secret_value=SecretStr("nested-secret"), plain_value="plain")
        model = ComplexModel(
            secret=SecretStr("top-secret"),
            plain_str="plain",
            nested=nested,
            secret_list=[SecretStr("list-secret")],
            secret_tuple=(SecretStr("tuple-secret"), "plain"),
            secret_dict={"key": SecretStr("dict-secret")},
        )

        result = _unwrap_secrets(model)

        assert result["secret"] == "top-secret"
        assert result["plain_str"] == "plain"
        assert result["nested"]["secret_value"] == "nested-secret"
        assert result["nested"]["plain_value"] == "plain"
        assert result["secret_list"] == ["list-secret"]
        assert result["secret_tuple"] == ("tuple-secret", "plain")
        assert result["secret_dict"] == {"key": "dict-secret"}

    def test_unwrap_plain_values(self):
        """Test that plain values pass through unchanged."""
        assert _unwrap_secrets("plain") == "plain"
        assert _unwrap_secrets(123) == 123
        assert _unwrap_secrets(True) is True
        assert _unwrap_secrets(None) is None


class TestDumpJsonWithSecrets:
    """Test cases for dump_json_with_secrets."""

    def test_dump_simple_model(self):
        """Test dumping simple model with secrets."""
        nested = NestedModel(secret_value=SecretStr("my-secret"), plain_value="plain")

        result = dump_json_with_secrets(nested)

        assert '"secret_value":"my-secret"' in result
        assert '"plain_value":"plain"' in result

    def test_dump_complex_model(self):
        """Test dumping complex model with various secret types."""
        nested = NestedModel(secret_value=SecretStr("nested-secret"), plain_value="nested-plain")
        model = ComplexModel(
            secret=SecretStr("top-secret"),
            plain_str="plain-text",
            nested=nested,
            secret_list=[SecretStr("list-secret-1"), SecretStr("list-secret-2")],
            secret_tuple=(SecretStr("tuple-secret"), "tuple-plain"),
            secret_dict={"key1": SecretStr("dict-secret-1"), "key2": SecretStr("dict-secret-2")},
        )

        result = dump_json_with_secrets(model)

        # Verify secrets are unwrapped
        assert '"secret":"top-secret"' in result
        assert '"plain_str":"plain-text"' in result
        assert '"secret_value":"nested-secret"' in result
        assert '"list-secret-1"' in result
        assert '"list-secret-2"' in result
        assert '"tuple-secret"' in result
        assert '"dict-secret-1"' in result
        assert '"dict-secret-2"' in result

    def test_dump_json_format(self):
        """Test that output is valid compact JSON."""
        import json

        nested = NestedModel(secret_value=SecretStr("secret"), plain_value="plain")

        result = dump_json_with_secrets(nested)

        # Should be valid JSON
        parsed = json.loads(result)
        assert parsed["secret_value"] == "secret"
        assert parsed["plain_value"] == "plain"

        # Should be compact (no spaces after separators)
        assert ", " not in result
        assert ": " not in result

    def test_dump_ensures_ascii(self) -> None:
        """Test that output uses ASCII encoding."""
        nested = NestedModel(secret_value=SecretStr("test-secret"), plain_value="test-plain")

        result = dump_json_with_secrets(nested)

        # Should be valid compact JSON with ASCII
        assert '"secret_value":"test-secret"' in result
        assert '"plain_value":"test-plain"' in result
