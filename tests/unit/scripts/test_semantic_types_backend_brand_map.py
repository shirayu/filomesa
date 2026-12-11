from pathlib import Path

from scripts.packages.semantic_types.backend_scanner import collect_brand_map
from scripts.packages.semantic_types.policy import load_policy


def test_collect_brand_map_prefers_registered_semantic_type_over_external_name_token(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "presentation"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        """
from pydantic import BaseModel
from filomesa.domain.value_objects.identifiers import ByteSize

class ModelResponse(BaseModel):
    model_size_bytes: ByteSize | None = None
""",
        encoding="utf-8",
    )

    brand_map = collect_brand_map(tmp_path, load_policy())

    assert brand_map == {"ModelResponse.model_size_bytes": "ByteSize"}


def test_collect_brand_map_records_non_candidate_pydantic_field_by_direct_annotation(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "domain" / "value_objects"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        """
from pydantic import BaseModel

class TextAttachmentPart(BaseModel):
    filename: TextAttachmentFilename

class OtherFilename(BaseModel):
    filename: str

class SettingPatch(BaseModel):
    model_preferences: dict[ModelAnnotationKey, object]
""",
        encoding="utf-8",
    )

    brand_map = collect_brand_map(tmp_path, load_policy())

    assert brand_map == {"TextAttachmentPart.filename": "TextAttachmentFilename"}


def test_collect_brand_map_records_pydantic_model_fields_and_route_parameters(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "presentation"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        """
from pydantic import BaseModel

class Router:
    def get(self, path: str):
        return lambda function: function

router = Router()

class ChatSessionResponse(BaseModel):
    session_id: SessionId
    workflow_preset_id: WorkflowPresetId

@router.get("/sessions/{session_id}")
def get_chat_history(session_id: SessionId) -> None: ...
""",
        encoding="utf-8",
    )

    brand_map = collect_brand_map(tmp_path, load_policy())

    assert brand_map == {
        "ChatSessionResponse.session_id": "SessionId",
        "ChatSessionResponse.workflow_preset_id": "WorkflowPresetId",
        "get_chat_history.session_id": "SessionId",
    }


def test_collect_brand_map_records_structured_route_parameters(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "presentation"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        """
class Router:
    def put(self, path: str):
        return lambda function: function

router = Router()

@router.put("/workflows/{workflow_id}")
def update_user_workflow(workflow_id: WorkflowId) -> None: ...
""",
        encoding="utf-8",
    )

    brand_map = collect_brand_map(tmp_path, load_policy())

    assert brand_map == {"update_user_workflow.workflow_id": "WorkflowId"}


def test_collect_brand_map_records_generic_id_field_by_annotation(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "presentation"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        """
from pydantic import BaseModel

class ChatMessageResponse(BaseModel):
    id: MessageId | None

class ChatSessionResponse(BaseModel):
    id: SessionId

class Plain(BaseModel):
    id: str
""",
        encoding="utf-8",
    )

    brand_map = collect_brand_map(tmp_path, load_policy())

    assert brand_map == {
        "ChatMessageResponse.id": "MessageId",
        "ChatSessionResponse.id": "SessionId",
    }


def test_collect_brand_map_ignores_non_brand_and_non_matching_declarations(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "presentation"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        """
from pydantic import BaseModel

class Plain:
    session_id: str

class Response(BaseModel):
    text_content: str
""",
        encoding="utf-8",
    )

    assert collect_brand_map(tmp_path, load_policy()) == {}


def test_collect_brand_map_resolves_inheritance(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "presentation"
    package.mkdir(parents=True)
    (package / "sample.py").write_text(
        """
from pydantic import BaseModel

class Parent(BaseModel):
    id: SessionId
    title: str

class Child(Parent):
    extra_field: str
""",
        encoding="utf-8",
    )

    brand_map = collect_brand_map(tmp_path, load_policy())

    assert brand_map == {
        "Parent.id": "SessionId",
        "Child.id": "SessionId",
    }
