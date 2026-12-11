"""ContentPart discriminated union — provider-neutral message part types.

See content_part_operations.py for related parsing and derivation helpers.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    Tag,
    WithJsonSchema,
    field_validator,
)

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.decision_question import DecisionQuestion
from filomesa.domain.value_objects.identifiers import (
    MediaAssetId,
    PartId,
    TextAttachmentFilename,
    WireModelId,
    generate_part_id,
)
from filomesa.domain.value_objects.system_one import (
    SYSTEM_ONE_MAX_QUESTIONS,
    SystemOneAnswer,
    SystemOneQuestionId,
    SystemOneUsage,
)


class ContentPartType(StrEnum):
    TEXT = "text"
    IMAGE = "image"
    INPUT_AUDIO = "input_audio"
    OUTPUT_AUDIO = "output_audio"
    DOCUMENT = "document"
    REASONING = "reasoning"
    TEXT_ATTACHMENT = "text_attachment"
    DECISION_INPUT = "decision_input"
    DECISION_OUTPUT = "decision_output"


TEMPORARY_EXPIRE_PART_TYPES: tuple[ContentPartType, ...] = (ContentPartType.IMAGE,)


class ImageQualityHint(StrEnum):
    LOW = "low"
    HIGH = "high"
    AUTO = "auto"


class ContentPartKind(StrEnum):
    """Origin of a content part: who produced it."""

    USER_ATTACHMENT = "user_attachment"
    ASSISTANT_ARTIFACT = "assistant_artifact"


TextPartTypeField = Annotated[
    ContentPartType,
    WithJsonSchema({"type": "string", "const": ContentPartType.TEXT.value}),
]
ImagePartTypeField = Annotated[
    ContentPartType,
    WithJsonSchema({"type": "string", "const": ContentPartType.IMAGE.value}),
]
InputAudioPartTypeField = Annotated[
    ContentPartType,
    WithJsonSchema({"type": "string", "const": ContentPartType.INPUT_AUDIO.value}),
]
OutputAudioPartTypeField = Annotated[
    ContentPartType,
    WithJsonSchema({"type": "string", "const": ContentPartType.OUTPUT_AUDIO.value}),
]
DocumentPartTypeField = Annotated[
    ContentPartType,
    WithJsonSchema({"type": "string", "const": ContentPartType.DOCUMENT.value}),
]
ReasoningPartTypeField = Annotated[
    ContentPartType,
    WithJsonSchema({"type": "string", "const": ContentPartType.REASONING.value}),
]
TextAttachmentPartTypeField = Annotated[
    ContentPartType,
    WithJsonSchema({"type": "string", "const": ContentPartType.TEXT_ATTACHMENT.value}),
]
DecisionInputPartTypeField = Annotated[
    ContentPartType,
    WithJsonSchema({"type": "string", "const": ContentPartType.DECISION_INPUT.value}),
]
DecisionOutputPartTypeField = Annotated[
    ContentPartType,
    WithJsonSchema({"type": "string", "const": ContentPartType.DECISION_OUTPUT.value}),
]


class TextPart(BaseModel):
    id: PartId = Field(default_factory=generate_part_id)
    type: TextPartTypeField = Field(...)
    text: str

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: ContentPartType) -> ContentPartType:
        return _ensure_part_type(value, ContentPartType.TEXT)

    def is_empty(self) -> bool:
        return self.text.strip() == ""


class TextAttachmentPart(BaseModel):
    """User-attached plain text file (.txt/.md), stored inline rather than via media upload."""

    id: PartId = Field(default_factory=generate_part_id)
    type: TextAttachmentPartTypeField = Field(...)
    kind: ContentPartKind = ContentPartKind.USER_ATTACHMENT
    filename: TextAttachmentFilename
    text: str

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: ContentPartType) -> ContentPartType:
        return _ensure_part_type(value, ContentPartType.TEXT_ATTACHMENT)

    def is_empty(self) -> bool:
        return self.text.strip() == ""


class ImagePart(BaseModel):
    """Image content with one or more stored media variants."""

    id: PartId = Field(default_factory=generate_part_id)
    type: ImagePartTypeField = Field(...)
    media_type: str
    media_asset_id: MediaAssetId = Field(...)
    quality_hint: ImageQualityHint | None = None

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: ContentPartType) -> ContentPartType:
        return _ensure_part_type(value, ContentPartType.IMAGE)

    def is_empty(self) -> bool:
        return not self.media_asset_id or not self.media_type


class InputAudioPart(BaseModel):
    """Input audio content referenced by a media storage key."""

    id: PartId = Field(default_factory=generate_part_id)
    type: InputAudioPartTypeField = Field(...)
    media_asset_id: MediaAssetId = Field(...)
    media_type: str
    format: str

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: ContentPartType) -> ContentPartType:
        return _ensure_part_type(value, ContentPartType.INPUT_AUDIO)

    def is_empty(self) -> bool:
        return not self.media_asset_id or not self.media_type


class OutputAudioPart(BaseModel):
    """Output audio content referenced by a media storage key."""

    id: PartId = Field(default_factory=generate_part_id)
    type: OutputAudioPartTypeField = Field(...)
    media_asset_id: MediaAssetId = Field(...)
    media_type: str
    transcript: str | None = None

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: ContentPartType) -> ContentPartType:
        return _ensure_part_type(value, ContentPartType.OUTPUT_AUDIO)

    def is_empty(self) -> bool:
        return not self.media_asset_id or not self.media_type


class DocumentPart(BaseModel):
    """Document content referenced by a media storage key."""

    id: PartId = Field(default_factory=generate_part_id)
    type: DocumentPartTypeField = Field(...)
    media_asset_id: MediaAssetId = Field(...)
    media_type: str
    title: str | None = None

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: ContentPartType) -> ContentPartType:
        return _ensure_part_type(value, ContentPartType.DOCUMENT)

    def is_empty(self) -> bool:
        return not self.media_asset_id or not self.media_type


class ReasoningPart(BaseModel):
    """Assistant message reasoning transcript."""

    id: PartId = Field(default_factory=generate_part_id)
    type: ReasoningPartTypeField = Field(...)
    thinking: str

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: ContentPartType) -> ContentPartType:
        return _ensure_part_type(value, ContentPartType.REASONING)

    def is_empty(self) -> bool:
        return self.thinking.strip() == ""


class DecisionInputPart(BaseModel):
    """User-side System One request; its images stay ordinary ``ImagePart`` values in the same message."""

    id: PartId = Field(default_factory=generate_part_id)
    type: DecisionInputPartTypeField = Field(...)
    model: WireModelId
    state: str = Field(description="State text; JSON values are stored as deterministic JSON text")
    questions: dict[SystemOneQuestionId, DecisionQuestion] = Field(min_length=1, max_length=SYSTEM_ONE_MAX_QUESTIONS)

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: ContentPartType) -> ContentPartType:
        return _ensure_part_type(value, ContentPartType.DECISION_INPUT)

    def is_empty(self) -> bool:
        return False


class DecisionOutputPart(BaseModel):
    """Assistant-side System One result: typed answers by question ID; probabilities are uncalibrated."""

    id: PartId = Field(default_factory=generate_part_id)
    type: DecisionOutputPartTypeField = Field(...)
    model: WireModelId
    answers: dict[SystemOneQuestionId, SystemOneAnswer] = Field(min_length=1, max_length=SYSTEM_ONE_MAX_QUESTIONS)
    usage: SystemOneUsage

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: ContentPartType) -> ContentPartType:
        return _ensure_part_type(value, ContentPartType.DECISION_OUTPUT)

    def is_empty(self) -> bool:
        return False


class UnknownPart(BaseModel):
    """Fallback for future/unknown part types; id backfilled by normalize_part_ids()."""

    model_config = ConfigDict(extra="allow")

    id: PartId = Field(default_factory=generate_part_id)
    type: str

    def is_empty(self) -> bool:
        return False


def _ensure_part_type(value: ContentPartType, expected: ContentPartType) -> ContentPartType:
    if value != expected:
        msg = f"part type must be {expected.value}"
        raise AppException(ValidationErrorCode.FIELD_INVALID, msg)
    return value


def _content_part_discriminator(v: object) -> str:
    if isinstance(v, dict):
        raw: object = v.get("type", "")  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType, reportUnknownVariableType]  # dict[str,?] from JSON
        part_type = str(raw)  # pyright: ignore[reportUnknownArgumentType]  # raw is opaque object from JSON dict
    else:
        part_type = str(getattr(v, "type", ""))
    known_types = {item.value for item in ContentPartType}
    return part_type if part_type in known_types else "__unknown__"


ContentPart = Annotated[
    Annotated[TextPart, Tag(ContentPartType.TEXT)]
    | Annotated[TextAttachmentPart, Tag(ContentPartType.TEXT_ATTACHMENT)]
    | Annotated[ImagePart, Tag(ContentPartType.IMAGE)]
    | Annotated[InputAudioPart, Tag(ContentPartType.INPUT_AUDIO)]
    | Annotated[OutputAudioPart, Tag(ContentPartType.OUTPUT_AUDIO)]
    | Annotated[DocumentPart, Tag(ContentPartType.DOCUMENT)]
    | Annotated[ReasoningPart, Tag(ContentPartType.REASONING)]
    | Annotated[DecisionInputPart, Tag(ContentPartType.DECISION_INPUT)]
    | Annotated[DecisionOutputPart, Tag(ContentPartType.DECISION_OUTPUT)]
    | Annotated[UnknownPart, Tag("__unknown__")],
    Discriminator(_content_part_discriminator),
]
