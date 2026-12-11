"""Root of the retained Alembic history.

Earlier revisions were removed so that this revision is the root. It is a
no-op: fresh provisioning creates the schema from metadata (including
``chat_sessions.import_source_hash`` and its unique index) and stamps this head.
Databases stamped with a removed revision are reported as unknown and cannot be
upgraded.
"""

from collections.abc import Sequence

revision: str = "d4e5f6a7b8c9"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Do nothing: the schema is created from metadata."""


def downgrade() -> None:
    """Do nothing: this revision is the root of the retained history."""
