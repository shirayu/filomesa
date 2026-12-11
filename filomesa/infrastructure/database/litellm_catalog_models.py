"""SQLModel persistence model for the parsed LiteLLM catalog."""

from datetime import UTC, datetime
from typing import ClassVar

from sqlmodel import Field, SQLModel

from filomesa.infrastructure.database.model_utils import utc_datetime_column


class LiteLLMCatalogCacheModel(SQLModel, table=True):
    """Singleton row containing the last successful parsed catalog fetch."""

    __tablename__: ClassVar[str] = "litellm_catalog_cache"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel table name override

    id: int = Field(default=1, primary_key=True)
    catalog_json: str = Field(default="{}")
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=utc_datetime_column())
    fetch_url: str | None = Field(default=None, nullable=True)
