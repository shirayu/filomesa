"""Production runtime-write ownership coverage for browser-check cleanup."""

from __future__ import annotations

import pytest
from fastapi import FastAPI, Request
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import create_async_engine

from filomesa.domain.value_objects.identifiers import SessionId
from filomesa.infrastructure.database.runtime_write_contract import DatabaseRoleId, RuntimeWriteIssuerId
from filomesa.presentation.dependencies.infrastructure_dependencies import (
    create_recovery_runtime_write_unit_of_work_factory,
    get_background_runtime_write_unit_of_work_factory,
    get_public_runtime_write_unit_of_work,
)
from filomesa.presentation.maintenance_jobs import (
    _create_browser_check_cleanup_runtime_write_uow_factory,
    _create_maintenance_runtime_write_uow_factory,
)
from scripts.tools.manual_ui_check_user import _make_runtime_write_uow
from tests.integration.conftest import DatabaseIdentityTestCredentials
from tests.integration.runtime_write_epoch_test_support import (
    CURRENT_TOKEN,
    assert_runtime_provider,
    prepare_epoch_database,
)
from tests.integration.test_runtime_write_epoch import (
    OWNERSHIP_FIXTURE,
    _database_identity,
    _public_registration,
    _runtime_app,
    _runtime_request,
)


async def _assert_all_production_runtime_providers(
    *,
    app: FastAPI,
    request: Request,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
    session_id: SessionId,
) -> None:
    providers = {
        RuntimeWriteIssuerId.PUBLIC.value: (
            lambda: get_public_runtime_write_unit_of_work(request, _public_registration()),
            "public-provider-write",
        ),
        RuntimeWriteIssuerId.BACKGROUND.value: (
            get_background_runtime_write_unit_of_work_factory(request),
            "background-provider-write",
        ),
        RuntimeWriteIssuerId.RECOVERY.value: (
            create_recovery_runtime_write_unit_of_work_factory(app),
            "recovery-provider-write",
        ),
        RuntimeWriteIssuerId.MAINTENANCE.value: (
            _create_maintenance_runtime_write_uow_factory(app),
            "maintenance-provider-write",
        ),
        RuntimeWriteIssuerId.BROWSER_CHECK_CLEANUP.value: (
            _create_browser_check_cleanup_runtime_write_uow_factory(app),
            "browser-check-cleanup-provider-write",
        ),
        RuntimeWriteIssuerId.MANUAL_UI_CHECK_CLI.value: (
            lambda: _make_runtime_write_uow(app.state.db_manager, SecretStr(CURRENT_TOKEN)),
            "manual-ui-check-cli-provider-write",
        ),
    }
    assert set(providers) == {expectation.issuer_id.value for expectation in OWNERSHIP_FIXTURE.runtime_commands}
    runtime_identity = _database_identity(DatabaseRoleId.RUNTIME.value)
    for expectation in OWNERSHIP_FIXTURE.runtime_commands:
        issue_uow, title = providers[expectation.issuer_id.value]
        await assert_runtime_provider(
            issue_uow=issue_uow,
            expectation=expectation,
            identity=runtime_identity,
            expected_login=database_identity_test_credentials.runtime_login,
            session_id=session_id,
            title=title,
        )


@pytest.mark.asyncio
async def test_production_runtime_providers_preserve_identity_to_database(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    owner_engine = create_async_engine(isolated_database_url, hide_parameters=True)
    runtime_url = database_identity_test_credentials.runtime_url(isolated_database_url)
    app = _runtime_app(runtime_url)
    request = _runtime_request(app)
    try:
        async with owner_engine.begin() as connection:
            _, ids = await prepare_epoch_database(connection)
        await _assert_all_production_runtime_providers(
            app=app,
            request=request,
            database_identity_test_credentials=database_identity_test_credentials,
            session_id=ids.session,
        )
    finally:
        await app.state.db_manager.close()
        await owner_engine.dispose()
