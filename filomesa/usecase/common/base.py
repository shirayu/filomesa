from typing import Protocol, TypeVar

TRequest = TypeVar("TRequest", contravariant=True)
TResponse = TypeVar("TResponse", covariant=True)


class BaseUseCase(Protocol[TRequest, TResponse]):
    """Abstract base class for all use cases.

    Use cases represent application business logic and orchestrate
    domain services and repositories to fulfill specific user requirements.

    Each use case should:
    - Have a single responsibility (one business workflow)
    - Be independent and testable
    - Accept a request object and return a response object
    - Handle application-level business logic and validation
    """

    async def execute(self, request: TRequest) -> TResponse:
        """Execute the use case with the given request.

        Args:
            request: The input data for the use case

        Returns:
            The result of the use case execution

        Raises:
            AppException: For authentication/authorization failures
            AppException: For business rule violations
            Other domain-specific errors
        """
        ...  # pragma: no cover
