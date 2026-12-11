"""SQLAlchemy implementation of the Unit of Work protocol."""

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ConfigDict, SecretStr
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.infrastructure.database.database_role_binding import (
    DatabaseRoleBindingReceipt,
    bind_database_role,
)
from filomesa.infrastructure.database.integrity_error_classification import classify_integrity_error
from filomesa.infrastructure.database.runtime_write_contract import (
    RUNTIME_EPOCH_SETTING,
    DatabaseRoleId,
    RuntimeCommandRegistration,
    RuntimeWriteIssuerId,
    RuntimeWriteOwnerProof,
    runtime_command_registration,
)
from filomesa.infrastructure.database.unit_of_work_active_repositories import ActiveRepositories
from filomesa.infrastructure.database.unit_of_work_capability_repositories import (
    OperatorRepositoryAccessMixin,
    RuntimeWriteRepositoryAccessMixin,
)
from filomesa.infrastructure.database.unit_of_work_repositories import (
    UnitOfWorkRepositoryAccessMixin,
)

_UOW_NOT_ENTERED = "UnitOfWork not entered - use 'async with uow:' first"
_UOW_ALREADY_ENTERED = "UnitOfWork already entered"
_RUNTIME_WRITE_GRANT_SEAL = object()


class _RuntimeWriteGrant(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    token: SecretStr
    registration: RuntimeCommandRegistration
    owner_proof: RuntimeWriteOwnerProof
    seal: object


class SqlAlchemyUnitOfWork(UnitOfWorkRepositoryAccessMixin):
    """Manage one SQLAlchemy transaction and expose repository interfaces."""

    def __init__(self, session_factory: Callable[[], AsyncSession]):
        self._session_factory = session_factory
        self._session: AsyncSession | None = None
        self._repositories: ActiveRepositories | None = None

    async def __aenter__(self) -> SqlAlchemyUnitOfWork:
        """Enter context manager and initialize repositories."""
        if self._session is not None:
            raise RuntimeError(_UOW_ALREADY_ENTERED)

        self._session = self._session_factory()
        self._repositories = ActiveRepositories.create(self._session)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: Any,
    ) -> None:
        """Exit context manager, rolling back on error and closing the session."""
        if exc_type is not None:
            await self.rollback()

        if self._session:
            await self._session.close()

        self._session = None
        self._repositories = None

    async def commit(self) -> None:
        """Commit the current transaction."""
        if self._session is None:
            raise RuntimeError(_UOW_NOT_ENTERED)
        try:
            await self._session.commit()
        except IntegrityError as error:
            classified_error = classify_integrity_error(error)
            if classified_error is not None:
                raise classified_error from error
            raise

    async def rollback(self) -> None:
        """Rollback the current transaction."""
        if self._session is None:
            raise RuntimeError(_UOW_NOT_ENTERED)
        await self._session.rollback()

    async def run_sync(self, callback: Callable[[Any], Any]) -> Any:
        """Run an infrastructure callback on this UoW's transaction connection."""
        if self._session is None:
            raise RuntimeError(_UOW_NOT_ENTERED)
        connection = await self._session.connection()
        return await connection.run_sync(callback)

    @property
    def _repos(self) -> ActiveRepositories:
        if self._repositories is None:
            raise RuntimeError(_UOW_NOT_ENTERED)
        return self._repositories


class RuntimeWriteUnitOfWork(RuntimeWriteRepositoryAccessMixin, SqlAlchemyUnitOfWork):
    """Inject the active runtime epoch secret into one local transaction."""

    def __init__(self, session_factory: Callable[[], AsyncSession], grant: _RuntimeWriteGrant):
        if grant.seal is not _RUNTIME_WRITE_GRANT_SEAL:
            raise RuntimeError("RuntimeWriteUnitOfWork requires a canonical issuer grant")
        super().__init__(session_factory)
        self._grant = grant
        self._database_role_binding: DatabaseRoleBindingReceipt | None = None

    @property
    def issuer_id(self) -> RuntimeWriteIssuerId:
        """Return the non-secret capability owner identity."""
        return self._grant.owner_proof.issuer_id

    @property
    def owner_proof(self) -> RuntimeWriteOwnerProof:
        """Return the non-secret composition owner proof."""
        return self._grant.owner_proof

    @property
    def command_registration(self) -> RuntimeCommandRegistration:
        """Return the checked-in runtime command registration."""
        return self._grant.registration

    @property
    def database_role_binding(self) -> DatabaseRoleBindingReceipt:
        """Return the active non-secret database identity proof."""
        if self._database_role_binding is None:
            raise RuntimeError(_UOW_NOT_ENTERED)
        return self._database_role_binding

    async def __aenter__(self) -> RuntimeWriteUnitOfWork:
        await super().__aenter__()
        session = self._session
        if session is None:  # pragma: no cover - established by the base class
            raise RuntimeError(_UOW_NOT_ENTERED)
        try:
            self._database_role_binding = await bind_database_role(session, DatabaseRoleId.RUNTIME)
            # lint: raw-sql-exempt - PostgreSQL set_config installs the trigger-required transaction-local epoch token.
            await session.execute(
                text(f"SELECT set_config('{RUNTIME_EPOCH_SETTING}', :epoch_token, true)"),
                {"epoch_token": self._grant.token.get_secret_value()},
            )
        except BaseException as error:
            self._database_role_binding = None
            await super().__aexit__(type(error), error, error.__traceback__)
            raise
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: Any,
    ) -> None:
        try:
            await super().__aexit__(exc_type, exc_val, exc_tb)
        finally:
            self._database_role_binding = None


class RuntimeWriteUnitOfWorkIssuer:
    """Issue epoch-bound transactions for one checked-in runtime owner."""

    def __init__(
        self,
        session_factory: Callable[[], AsyncSession],
        epoch_token: SecretStr,
        owner_proof: RuntimeWriteOwnerProof,
    ):
        self._session_factory = session_factory
        self._epoch_token = epoch_token
        self._owner_proof = owner_proof
        self._registration = runtime_command_registration(owner_proof.issuer_id)

    @property
    def owner_proof(self) -> RuntimeWriteOwnerProof:
        """Return non-secret composition evidence for tests and diagnostics."""
        return self._owner_proof

    def issue(self) -> RuntimeWriteUnitOfWork:
        """Create one transaction carrying this issuer's sealed grant."""
        return RuntimeWriteUnitOfWork(
            self._session_factory,
            _RuntimeWriteGrant(
                token=self._epoch_token,
                registration=self._registration,
                owner_proof=self._owner_proof,
                seal=_RUNTIME_WRITE_GRANT_SEAL,
            ),
        )


class OperatorUnitOfWork(OperatorRepositoryAccessMixin, SqlAlchemyUnitOfWork):
    """Operator-only control-plane transaction without runtime-write capability."""

    def __init__(self, session_factory: Callable[[], AsyncSession]):
        super().__init__(session_factory)
        self._database_role_binding: DatabaseRoleBindingReceipt | None = None

    @property
    def database_role_binding(self) -> DatabaseRoleBindingReceipt:
        """Return the active non-secret database identity proof."""
        if self._database_role_binding is None:
            raise RuntimeError(_UOW_NOT_ENTERED)
        return self._database_role_binding

    async def __aenter__(self) -> OperatorUnitOfWork:
        await super().__aenter__()
        session = self._session
        if session is None:  # pragma: no cover - established by the base class
            raise RuntimeError(_UOW_NOT_ENTERED)
        try:
            self._database_role_binding = await bind_database_role(session, DatabaseRoleId.OPERATOR)
        except BaseException as error:
            self._database_role_binding = None
            await super().__aexit__(type(error), error, error.__traceback__)
            raise
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: Any,
    ) -> None:
        try:
            await super().__aexit__(exc_type, exc_val, exc_tb)
        finally:
            self._database_role_binding = None
