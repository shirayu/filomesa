"""${message}

Revision ID: ${up_revision}
Revises: ${down_revision | comma,n}
Create Date: ${create_date}
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
${imports if imports else ""}

revision: str = ${repr(up_revision)}
down_revision: str | Sequence[str] | None = ${repr(down_revision)}
branch_labels: str | Sequence[str] | None = ${repr(branch_labels)}
depends_on: str | Sequence[str] | None = ${repr(depends_on)}


def upgrade() -> None:
    """Apply transaction-safe DB-only operations and verify required data invariants.

    The migration runner owns the connection and transaction. Do not commit,
    create an engine, use an autocommit block, or perform filesystem/network I/O.
    Recovery after commit is a backup restore or a new reviewed forward revision.
    """
    ${upgrades if upgrades else "pass"}


def downgrade() -> None:
    """Describe review-candidate reversal only; no public downgrade command is provided."""
    ${downgrades if downgrades else "pass"}
