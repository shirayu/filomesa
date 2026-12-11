"""Validated lint guide metadata models."""

from enum import StrEnum
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

LintGuideId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]*(\.[a-z][a-z0-9-]*)+$")]
LintTaskName = Annotated[str, Field(pattern=r"^(build|lint|tool):[a-z0-9][a-z0-9:-]*$")]


class LintGuideCategory(StrEnum):
    STYLE = "style"
    ARCHITECTURE = "architecture"
    CONTRACTS = "contracts"
    PROVIDERS = "providers"
    HARDCODE = "hardcode"
    UX = "ux"
    REPO = "repo"
    DEADCODE = "deadcode"
    COMPAT_EXPORTS = "compat-exports"
    TESTS = "tests"


class LintGuidePriority(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class LintGuideAudience(StrEnum):
    AGENT = "agent"
    HUMAN = "human"
    MAINTAINER = "maintainer"


class LintGuide(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: LintGuideId
    source: Path
    task: LintTaskName
    category: LintGuideCategory
    priority: LintGuidePriority
    audiences: tuple[LintGuideAudience, ...] = (LintGuideAudience.HUMAN,)
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    docs: tuple[Path, ...] = ()
    checks: tuple[LintTaskName, ...] = ()
    tags: tuple[str, ...] = ()

    @field_validator("docs")
    @classmethod
    def _validate_docs(cls, docs: tuple[Path, ...]) -> tuple[Path, ...]:
        for doc in docs:
            if doc.is_absolute():
                raise ValueError(f"doc path must be relative: {doc}")
            if ".." in doc.parts:
                raise ValueError(f"doc path must not escape the repository: {doc}")
            if doc.parts and doc.parts[0] != "docs":
                raise ValueError(f"doc path must be under docs/: {doc}")
        return docs

    @field_validator("source")
    @classmethod
    def _validate_source(cls, source: Path) -> Path:
        if source.is_absolute():
            raise ValueError(f"source path must be relative: {source}")
        if ".." in source.parts:
            raise ValueError(f"source path must not escape the repository: {source}")
        if not source.parts or source.parts[0] != "scripts":
            raise ValueError(f"source path must be under scripts/: {source}")
        return source

    @field_validator("tags")
    @classmethod
    def _validate_tags(cls, tags: tuple[str, ...]) -> tuple[str, ...]:
        if len(tags) != len(set(tags)):
            raise ValueError("tags must be unique")
        for tag in tags:
            if not tag or tag.strip() != tag or " " in tag:
                raise ValueError(f"invalid tag: {tag!r}")
        return tags

    @model_validator(mode="after")
    def _validate_audience_uniqueness(self) -> LintGuide:
        if len(self.audiences) != len(set(self.audiences)):
            raise ValueError("audiences must be unique")
        if len(self.checks) != len(set(self.checks)):
            raise ValueError("checks must be unique")
        return self


class LintGuideCollection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: int = Field(default=1, ge=1)
    generated_by: str = "scripts/packages/lint_guides/collect.py"
    guides: tuple[LintGuide, ...]

    @model_validator(mode="after")
    def _validate_uniqueness(self) -> LintGuideCollection:
        guide_ids = [guide.id for guide in self.guides]
        if len(guide_ids) != len(set(guide_ids)):
            raise ValueError("guide ids must be unique")
        guide_tasks = [guide.task for guide in self.guides]
        if len(guide_tasks) != len(set(guide_tasks)):
            raise ValueError("guide tasks must be unique")
        return self
