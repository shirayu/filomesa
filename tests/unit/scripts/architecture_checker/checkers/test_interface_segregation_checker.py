"""Tests for interface segregation checker."""

import ast
from pathlib import Path

import pytest

from scripts.packages.architecture_checker.checkers.interface_segregation_checker import (
    InterfaceSegregationChecker,
)


@pytest.fixture
def project_root(tmp_path: Path) -> Path:
    """Create a temporary project root directory."""
    return tmp_path


@pytest.fixture
def domain_path(tmp_path: Path) -> Path:
    """Create a temporary domain directory with repository interfaces."""
    domain_dir = tmp_path / "domain"
    domain_dir.mkdir()
    repo_dir = domain_dir / "repositories"
    repo_dir.mkdir()

    # Create a sample repository interface
    repo_file = repo_dir / "user_repository.py"
    repo_file.write_text("""
from typing import Protocol

class UserRepositoryInterface(Protocol):
    async def get_user_by_id(self, user_id: int) -> User: ...
    async def get_user_by_username(self, username: str) -> User | None: ...
    async def get_user_by_email(self, email: str) -> User | None: ...
    async def create_user(self, user: User) -> User: ...
    async def update_user(self, user: User) -> User: ...
    async def delete_user(self, user_id: int) -> None: ...
    async def list_users(self) -> list[User]: ...
    async def count_users(self) -> int: ...
    async def get_user_with_password_hash(self, username: str) -> User | None: ...
    async def add_user_api_key(self, user_id: int, api_key: ApiKey) -> None: ...
""")

    return domain_dir


class TestInterfaceSegregationChecker:
    """Tests for InterfaceSegregationChecker."""

    def test_scan_repository_interfaces(self, project_root: Path, domain_path: Path) -> None:
        """Test that repository interfaces are correctly scanned."""
        checker = InterfaceSegregationChecker(project_root, domain_path, isp_threshold=30.0)

        assert "UserRepositoryInterface" in checker.repository_interfaces
        assert len(checker.repository_interfaces["UserRepositoryInterface"]) == 10

    def test_usecase_with_high_usage_rate(self, project_root: Path, domain_path: Path) -> None:
        """Test that UseCases with high interface usage are not flagged."""
        code = """
class CreateUserUseCase:
    def __init__(self, user_repository: UserRepositoryInterface):
        self._user_repository = user_repository

    async def execute(self, request):
        # Uses multiple methods from the interface
        existing_user = await self._user_repository.get_user_by_username(request.username)
        if existing_user:
            raise Exception("User exists")

        user = User(...)
        created_user = await self._user_repository.create_user(user)
        await self._user_repository.add_user_api_key(created_user.id, api_key)
        return created_user
"""
        tree = ast.parse(code)
        checker = InterfaceSegregationChecker(project_root, domain_path, isp_threshold=30.0)
        usecase_file = project_root / "usecase" / "test_usecase.py"
        usecase_file.parent.mkdir(parents=True, exist_ok=True)

        checker.check_file(usecase_file, tree)

        violations = checker.get_violations()
        assert len(violations) == 0

    def test_usecase_with_low_usage_rate(self, project_root: Path, domain_path: Path) -> None:
        """Test that UseCases with low interface usage are flagged as ISP violations."""
        code = """
class GetUserUseCase:
    def __init__(self, user_repository: UserRepositoryInterface):
        self._user_repository = user_repository

    async def execute(self, user_id: int):
        # Uses only one method from the interface
        return await self._user_repository.get_user_by_id(user_id)
"""
        tree = ast.parse(code)
        checker = InterfaceSegregationChecker(project_root, domain_path, isp_threshold=30.0)
        usecase_file = project_root / "usecase" / "test_usecase.py"
        usecase_file.parent.mkdir(parents=True, exist_ok=True)

        checker.check_file(usecase_file, tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].usecase_class == "GetUserUseCase"
        assert violations[0].interface_name == "UserRepositoryInterface"
        assert violations[0].total_methods == 10
        assert "get_user_by_id" in violations[0].used_methods
        assert violations[0].usage_rate == 10.0  # 1/10 = 10%

    def test_usecase_with_direct_injection(self, project_root: Path, domain_path: Path) -> None:
        """Test that UseCases with direct repository injection are analyzed."""
        code = """
class DeleteUserUseCase:
    def __init__(self, user_repository: UserRepositoryInterface):
        self._user_repository = user_repository

    async def execute(self, user_id: int):
        await self._user_repository.delete_user(user_id)
"""
        tree = ast.parse(code)
        checker = InterfaceSegregationChecker(project_root, domain_path, isp_threshold=30.0)
        usecase_file = project_root / "usecase" / "test_usecase.py"
        usecase_file.parent.mkdir(parents=True, exist_ok=True)

        checker.check_file(usecase_file, tree)

        violations = checker.get_violations()
        # Should detect violation - using only 1 method out of 10 (10%)
        assert len(violations) == 1
        assert violations[0].usecase_class == "DeleteUserUseCase"
        assert "delete_user" in violations[0].used_methods

    def test_threshold_configuration(self, project_root: Path, domain_path: Path) -> None:
        """Test that ISP threshold can be configured."""
        code = """
class ListUsersUseCase:
    def __init__(self, user_repository: UserRepositoryInterface):
        self._user_repository = user_repository

    async def execute(self):
        # Uses 2 out of 10 methods = 20%
        count = await self._user_repository.count_users()
        users = await self._user_repository.list_users()
        return {"users": users, "count": count}
"""
        tree = ast.parse(code)
        usecase_file = project_root / "usecase" / "test_usecase.py"
        usecase_file.parent.mkdir(parents=True, exist_ok=True)

        # With 30% threshold - should be flagged
        checker_30 = InterfaceSegregationChecker(project_root, domain_path, isp_threshold=30.0)
        checker_30.check_file(usecase_file, tree)
        assert len(checker_30.get_violations()) == 1

        # With 15% threshold - should NOT be flagged
        checker_15 = InterfaceSegregationChecker(project_root, domain_path, isp_threshold=15.0)
        checker_15.check_file(usecase_file, tree)
        assert len(checker_15.get_violations()) == 0

    def test_no_repository_usage(self, project_root: Path, domain_path: Path) -> None:
        """Test that UseCases without repository usage are not flagged."""
        code = """
class SomeOtherUseCase:
    def __init__(self, service: SomeService):
        self._service = service

    async def execute(self):
        return await self._service.do_something()
"""
        tree = ast.parse(code)
        checker = InterfaceSegregationChecker(project_root, domain_path, isp_threshold=30.0)
        usecase_file = project_root / "usecase" / "test_usecase.py"
        usecase_file.parent.mkdir(parents=True, exist_ok=True)

        checker.check_file(usecase_file, tree)

        violations = checker.get_violations()
        assert len(violations) == 0

    def test_interface_summary(self, project_root: Path, domain_path: Path) -> None:
        """Test that interface summary is correctly generated."""
        checker = InterfaceSegregationChecker(project_root, domain_path, isp_threshold=30.0)

        summary = checker.get_interface_summary()
        assert "UserRepositoryInterface" in summary
        assert summary["UserRepositoryInterface"] == 10

    def test_excluded_interface(self, project_root: Path, domain_path: Path) -> None:
        """Test that excluded interfaces are marked but still tracked."""
        code = """
class GetUserUseCase:
    def __init__(self, user_repository: UserRepositoryInterface):
        self._user_repository = user_repository

    async def execute(self, user_id: int):
        # Uses only one method from the interface
        return await self._user_repository.get_user_by_id(user_id)
"""
        tree = ast.parse(code)
        # Exclude UserRepositoryInterface
        checker = InterfaceSegregationChecker(
            project_root, domain_path, isp_threshold=30.0, excluded_interfaces=["UserRepositoryInterface"]
        )
        usecase_file = project_root / "usecase" / "test_usecase.py"
        usecase_file.parent.mkdir(parents=True, exist_ok=True)

        checker.check_file(usecase_file, tree)

        violations = checker.get_violations()
        # Should still have 1 violation, but marked as excluded
        assert len(violations) == 1
        assert violations[0].is_excluded is True
        assert violations[0].usecase_class == "GetUserUseCase"
        assert violations[0].interface_name == "UserRepositoryInterface"

    def test_method_call_counts(self, project_root: Path, domain_path: Path) -> None:
        """Test that method call counts are captured."""
        code = """
class GetUserUseCase:
    def __init__(self, user_repository: UserRepositoryInterface):
        self._user_repository = user_repository

    async def execute(self, user_id: int):
        user = await self._user_repository.get_user_by_id(user_id)
        if user:
            user = await self._user_repository.get_user_by_id(user_id)
        return user
"""
        tree = ast.parse(code)
        checker = InterfaceSegregationChecker(project_root, domain_path, isp_threshold=30.0)
        usecase_file = project_root / "usecase" / "test_usecase.py"
        usecase_file.parent.mkdir(parents=True, exist_ok=True)

        checker.check_file(usecase_file, tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].total_calls == 2
        assert violations[0].used_method_counts["get_user_by_id"] == 2

    def test_domain_service_no_isp_violation(self, project_root: Path, domain_path: Path) -> None:
        """Test that DomainServices do not create ISP violations even with low usage."""
        code = """
class UserDomainService:
    def __init__(self, user_repository: UserRepositoryInterface):
        self._user_repository = user_repository

    async def get_user(self, user_id: int):
        # Uses only one method - would be ISP violation for UseCase
        return await self._user_repository.get_user_by_id(user_id)
"""
        tree = ast.parse(code)
        checker = InterfaceSegregationChecker(project_root, domain_path, isp_threshold=30.0)
        # Path contains /services/ indicating DomainService
        service_file = project_root / "domain" / "services" / "user_service.py"
        service_file.parent.mkdir(parents=True, exist_ok=True)

        checker.check_file(service_file, tree)

        # Should have NO violations for DomainService
        violations = checker.get_violations()
        assert len(violations) == 0

        # But should track usage statistics
        assert "UserRepositoryInterface" in checker.service_usages
        assert len(checker.service_usages["UserRepositoryInterface"]) == 1
        assert checker.service_usages["UserRepositoryInterface"][0] == 10.0  # 1/10 = 10%

    def test_usecase_usages_tracked_separately(self, project_root: Path, domain_path: Path) -> None:
        """Test that UseCase and DomainService usages are tracked separately."""
        usecase_code = """
class GetUserUseCase:
    def __init__(self, user_repository: UserRepositoryInterface):
        self._user_repository = user_repository

    async def execute(self, user_id: int):
        return await self._user_repository.get_user_by_id(user_id)
"""
        service_code = """
class UserDomainService:
    def __init__(self, user_repository: UserRepositoryInterface):
        self._user_repository = user_repository

    async def find_user(self, username: str):
        return await self._user_repository.get_user_by_username(username)
"""
        checker = InterfaceSegregationChecker(project_root, domain_path, isp_threshold=30.0)

        # Check UseCase file
        usecase_file = project_root / "usecase" / "get_user.py"
        usecase_file.parent.mkdir(parents=True, exist_ok=True)
        checker.check_file(usecase_file, ast.parse(usecase_code))

        # Check DomainService file
        service_file = project_root / "domain" / "services" / "user_service.py"
        service_file.parent.mkdir(parents=True, exist_ok=True)
        checker.check_file(service_file, ast.parse(service_code))

        # UseCase should have violation
        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].usecase_class == "GetUserUseCase"

        # Check separate tracking
        assert len(checker.usecase_usages["UserRepositoryInterface"]) == 1
        assert len(checker.service_usages["UserRepositoryInterface"]) == 1

        # All usages should include both
        assert len(checker.all_usages["UserRepositoryInterface"]) == 2

    def test_is_usecase_flag_based_on_path(self, project_root: Path, domain_path: Path) -> None:
        """Test that is_usecase flag is correctly set based on file path."""
        code = """
class SomeClass:
    def __init__(self, user_repository: UserRepositoryInterface):
        self._user_repository = user_repository

    async def do_something(self):
        return await self._user_repository.get_user_by_id(1)
"""
        tree = ast.parse(code)
        checker = InterfaceSegregationChecker(project_root, domain_path, isp_threshold=30.0)

        # Test with usecase path - should create violation
        usecase_file = project_root / "application" / "usecase" / "some_usecase.py"
        usecase_file.parent.mkdir(parents=True, exist_ok=True)
        checker.check_file(usecase_file, tree)
        assert len(checker.get_violations()) == 1

        # Reset checker
        checker = InterfaceSegregationChecker(project_root, domain_path, isp_threshold=30.0)

        # Test with services path - should NOT create violation
        service_file = project_root / "domain" / "services" / "some_service.py"
        service_file.parent.mkdir(parents=True, exist_ok=True)
        checker.check_file(service_file, tree)
        assert len(checker.get_violations()) == 0
