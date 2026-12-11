"""Shared runtime-write-epoch seeding for tests that start the real server.

Protected mutations require a matching row in `runtime_write_epochs` whose
`token_digest` hashes the server's configured `FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN`.
Any test harness that starts the real server against a freshly created database must
seed this row before the server accepts protected writes.
"""

from __future__ import annotations

import hashlib
import uuid

from sqlalchemy import text

from filomesa.infrastructure.database.connection import DatabaseManager


async def seed_runtime_write_epoch(db_manager: DatabaseManager, epoch_token: str) -> None:
    """Insert (or leave untouched) the active runtime write epoch for `epoch_token`."""
    from filomesa.infrastructure.database.current_artifacts import (
        active_epoch_identity_function_sql,
    )

    async with db_manager.engine.begin() as connection:
        await connection.execute(
            text(
                """
                INSERT INTO runtime_write_epochs (
                    id, token_digest, release_identity, release_generation, active, activated_at, created_at
                )
                VALUES (:id, :digest, 'test-runtime', 1, true, now(), now())
                ON CONFLICT (token_digest) DO NOTHING
                """
            ),
            {
                "id": uuid.uuid4(),
                "digest": hashlib.sha256(epoch_token.encode("utf-8")).hexdigest(),
            },
        )
        await connection.execute(text(active_epoch_identity_function_sql()))
