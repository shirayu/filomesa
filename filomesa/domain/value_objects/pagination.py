"""Pagination value object."""

from pydantic import BaseModel, Field

from filomesa.domain.constants import PaginationSettings


class PaginationParams(BaseModel):
    """Pagination parameters with business constraints.

    Immutable value object that encapsulates pagination logic
    and ensures consistent pagination limits across the application.
    """

    offset: int = Field(
        ge=PaginationSettings.MIN_OFFSET, default=PaginationSettings.MIN_OFFSET, description="Number of items to skip"
    )
    limit: int = Field(
        gt=0,
        le=PaginationSettings.MAX_LIMIT,
        default=PaginationSettings.DEFAULT_LIMIT,
        description="Maximum number of items to return",
    )

    @classmethod
    def create(cls, offset: int | None = None, limit: int | None = None) -> PaginationParams:
        """Create pagination parameters with validation and defaults.

        Args:
            offset: Number of items to skip (defaults to 0)
            limit: Maximum number of items to return (defaults to DEFAULT_LIMIT)

        Returns:
            Validated pagination parameters
        """
        # Apply defaults and constraints
        validated_offset = max(offset or 0, PaginationSettings.MIN_OFFSET)

        if limit is None:
            validated_limit = PaginationSettings.DEFAULT_LIMIT
        elif limit <= 0:
            validated_limit = PaginationSettings.DEFAULT_LIMIT
        elif limit > PaginationSettings.MAX_LIMIT:
            validated_limit = PaginationSettings.MAX_LIMIT
        else:
            validated_limit = limit

        return cls(offset=validated_offset, limit=validated_limit)

    def next_page(self) -> PaginationParams:
        """Get pagination parameters for the next page."""
        return PaginationParams(offset=self.offset + self.limit, limit=self.limit)

    def previous_page(self) -> PaginationParams:
        """Get pagination parameters for the previous page."""
        new_offset = max(self.offset - self.limit, PaginationSettings.MIN_OFFSET)
        return PaginationParams(offset=new_offset, limit=self.limit)

    def has_previous_page(self) -> bool:
        """Check if there is a previous page."""
        return self.offset > PaginationSettings.MIN_OFFSET

    def has_next_page(self, total_count: int) -> bool:
        """Check if there is a next page given the total count."""
        return self.offset + self.limit < total_count
