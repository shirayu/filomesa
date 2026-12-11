from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ConfigDict

# Generic type variables for use case requests and responses
TUseCaseRequest = TypeVar("TUseCaseRequest", bound=BaseModel)
TUseCaseResponse = TypeVar("TUseCaseResponse", bound=BaseModel)


class UseCaseRequest(BaseModel):
    """Base class for all use case request models.

    Use case requests should:
    - Contain all input data needed for the use case
    - Be validated using Pydantic
    - Have clear, descriptive field names
    - Include proper type hints
    """

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        validate_assignment=True,
    )

    def is_field_set(self, field_name: str) -> bool:
        """Check if a field was explicitly set in the request."""
        return field_name in self.model_fields_set

    def get_set_fields(self) -> dict[str, Any]:
        """Get dictionary of only the fields that were explicitly set."""
        return {field: getattr(self, field) for field in self.model_fields_set}


class UseCaseResponse(BaseModel):
    """Base class for all use case response models.

    Use case responses should:
    - Contain all output data from the use case
    - Be serializable to JSON
    - Have clear, descriptive field names
    - Include proper type hints
    """

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        use_enum_values=True,
    )


class UseCaseRequestProtocol(Protocol):
    """Protocol for use case request objects."""

    def model_dump(self) -> dict[str, str | int | float | bool | list[Any] | dict[str, Any] | None]:
        """Convert the request to a dictionary."""
        ...  # pragma: no cover


class UseCaseResponseProtocol(Protocol):
    """Protocol for use case response objects."""

    def model_dump(self) -> dict[str, str | int | float | bool | list[Any] | dict[str, Any] | None]:
        """Convert the response to a dictionary."""
        ...  # pragma: no cover


# Type aliases for common use case patterns
RequestType = TypeVar("RequestType", bound=UseCaseRequestProtocol)
ResponseType = TypeVar("ResponseType", bound=UseCaseResponseProtocol)
