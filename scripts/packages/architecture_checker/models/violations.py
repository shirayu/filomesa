"""Violation models for architecture checker."""

from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field


class DependencyViolation(BaseModel):
    """Represents a dependency rule violation."""

    file_path: Path
    line_num: int
    import_statement: str
    violation_type: str


class TransactionPatternViolation(BaseModel):
    """Represents a transaction management pattern violation in repository layer."""

    file_path: Path
    line_num: int
    method: str  # 'commit', 'rollback', or 'flush'
    code: str  # The actual code line


class AnemicDomainModelViolation(BaseModel):
    """Represents an anemic domain model violation."""

    file_path: Path
    class_name: str
    property_count: int
    business_method_count: int
    reason: str


class AggregateViolation(BaseModel):
    """Represents a DDD aggregate consistency violation."""

    file_path: Path
    line_num: int
    method_name: str
    entity_name: str  # Child entity being directly manipulated
    aggregate_root: str  # The aggregate root that should be used instead
    violation_type: str  # 'direct_save', 'direct_delete', or 'cross_aggregate_reference'
    reason: str


class UnitOfWorkViolation(BaseModel):
    """Represents a Unit of Work pattern violation in UseCase layer."""

    file_path: Path
    class_name: str
    method_name: str
    repositories_used: list[str]  # List of repository attribute names used
    reason: str


class InterfaceSegregationViolation(BaseModel):
    """Represents an Interface Segregation Principle violation."""

    file_path: Path
    usecase_class: str
    interface_name: str
    total_methods: int
    used_methods: list[str]
    used_method_counts: dict[str, int] = Field(default_factory=dict)
    total_calls: int = 0
    reason: str
    is_excluded: bool = False

    @property
    def usage_rate(self) -> float:
        """Calculate the usage rate as a percentage.

        Returns:
            Percentage of methods used (0-100)
        """
        if self.total_methods == 0:
            return 0.0
        return (len(self.used_methods) / self.total_methods) * 100


class UnitOfWorkUsageViolation(BaseModel):
    """Represents incorrect Unit of Work usage in UseCase layer."""

    file_path: Path
    class_name: str
    has_async_with: bool
    has_commit: bool
    reason: str


class RaiseExceptionViolation(BaseModel):
    """Represents a violation of the AppException enforcement rule."""

    file_path: Path
    line_num: int
    exception_type: str
    code: str
    expected: str = "AppException"
    reason: str


class RepositoryInterfaceRegistrationIssue(StrEnum):
    """Kinds of repository interface registration violations."""

    UNREGISTERED = "unregistered"
    DUAL_REGISTERED_AND_EXEMPT = "dual_registered_and_exempt"


class UnusedRepositoryInterfaceViolation(BaseModel):
    """Represents a repository interface with invalid UnitOfWork/exempt classification."""

    file_path: Path
    interface_name: str
    reason: str
    issue: RepositoryInterfaceRegistrationIssue = RepositoryInterfaceRegistrationIssue.UNREGISTERED
