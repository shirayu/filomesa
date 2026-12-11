"""Independent fixed fixtures for virtualized frontend list acceptance."""

from __future__ import annotations

import json
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import Page, Route

from filomesa.domain.value_objects.identifiers import SessionId

MEDIA_FIXTURE_ITEM_COUNT = 200
MEDIA_FIXTURE_PAGE_SIZE = 50


def media_fixture_item(index: int) -> dict[str, object]:
    # lint: primitive-type-exempt - deterministic wire identifier in an independent browser fixture
    media_id = f"00000000-0000-4000-8000-{index + 1:012d}"
    name_suffix = "x" * ((index % 5) * 18)
    return {
        "media_asset_id": media_id,
        "status": "unreferenced",
        "state": "persistent",
        "purpose": "vision",
        "display_name": f"virtua-media-{index:03d}.png{name_suffix}",
        "source_size_bytes": 2048 + index,
        "original_variant_size_bytes": 1024 + index,
        "stored_size_bytes": 1024 + index,
        "created_at": "2026-01-02T03:04:05Z",
        "content_type": "image/png",
        "expires_at": None,
        "preview_url": None,
        "download_url": f"/api/media/assets/{media_id}/content?representation=download",
        "referenced_session_count": 0,
        "image_properties": {"width": 200 + index % 3, "height": 150 + index % 7},
        "audio_properties": None,
        "variants": [],
    }


def media_fixture_payload(page_number: int) -> dict[str, object]:
    start = page_number * MEDIA_FIXTURE_PAGE_SIZE
    end = min(start + MEDIA_FIXTURE_PAGE_SIZE, MEDIA_FIXTURE_ITEM_COUNT)
    next_cursor = f"virtua-media-page-{page_number + 1}" if end < MEDIA_FIXTURE_ITEM_COUNT else None
    return {
        "items": [media_fixture_item(index) for index in range(start, end)],
        "next_cursor": next_cursor,
        "summary": {
            "total_source_size_bytes": sum(2048 + index for index in range(MEDIA_FIXTURE_ITEM_COUNT)),
            "total_original_variant_size_bytes": sum(1024 + index for index in range(MEDIA_FIXTURE_ITEM_COUNT)),
            "total_stored_size_bytes": sum(1024 + index for index in range(MEDIA_FIXTURE_ITEM_COUNT)),
            "total_variants_count": 0,
            "temporary_count": 0,
            "in_use_count": 0,
            "unreferenced_count": MEDIA_FIXTURE_ITEM_COUNT,
            "vision_count": MEDIA_FIXTURE_ITEM_COUNT,
            "audio_count": 0,
            "document_count": 0,
        },
    }


def install_media_fixture(page: Page) -> None:
    def handle_media(route: Route) -> None:
        request_url = urlparse(route.request.url)
        path = request_url.path
        if path != "/api/media":
            route.continue_()
            return
        cursor = parse_qs(request_url.query).get("cursor", [""])[0]
        page_number = int(cursor.removeprefix("virtua-media-page-")) if cursor else 0
        route.fulfill(status=200, content_type="application/json", body=json.dumps(media_fixture_payload(page_number)))

    page.route("**/api/media**", handle_media)


WORKFLOW_EXECUTION_FIXTURE_ITEM_COUNT = 200
WORKFLOW_EXECUTION_FIXTURE_PAGE_SIZE = 20
WORKFLOW_EXECUTION_REFRESH_INDEX = 79
WORKFLOW_EXECUTION_REFRESH_EVENT_ID = "virtua-workflow-event-079-refreshed"


def workflow_execution_fixture_entry(
    session_id: SessionId, index: int, *, refreshed: bool = False
) -> dict[str, object]:
    execution_id = f"00000000-0000-4000-9000-{index + 1:012d}"
    summary_lines = index % 6
    summary = {"detail": "\n".join(f"line-{line}" for line in range(summary_lines))} if summary_lines else None
    minute, second = divmod(index, 60)
    return {
        "execution_record": {
            "execution_id": execution_id,
            "session_id": str(session_id),
            "run_id": f"00000000-0000-4000-9100-{index + 1:012d}",
            "workflow_id": f"00000000-0000-4000-9200-{(index % 5) + 1:012d}",
            "event_id": (
                WORKFLOW_EXECUTION_REFRESH_EVENT_ID
                if refreshed and index == WORKFLOW_EXECUTION_REFRESH_INDEX
                else f"virtua-workflow-event-{index:03d}"
            ),
            "trigger": "trigger.chat.user_message_submitted",
            "emission_index": index,
            "status": "completed",
            # started_at increases monotonically with index so the panel's started_at-desc
            # sort keeps entry order == descending index; the test relies on this to find
            # a specific row after scrolling.
            "started_at": f"2026-01-02T{3 + minute // 60:02d}:{minute % 60:02d}:{second:02d}Z",
            "ended_at": f"2026-01-02T{3 + minute // 60:02d}:{minute % 60:02d}:{(second + 4) % 60:02d}Z",
            "error_code": None,
            "summary": summary,
        },
        "step_records": [],
    }


def workflow_execution_fixture_payload(
    session_id: SessionId, page_number: int, *, refreshed: bool = False
) -> dict[str, object]:
    start = page_number * WORKFLOW_EXECUTION_FIXTURE_PAGE_SIZE
    end = min(start + WORKFLOW_EXECUTION_FIXTURE_PAGE_SIZE, WORKFLOW_EXECUTION_FIXTURE_ITEM_COUNT)
    next_cursor = f"virtua-workflow-page-{page_number + 1}" if end < WORKFLOW_EXECUTION_FIXTURE_ITEM_COUNT else None
    return {
        "entries": [
            workflow_execution_fixture_entry(session_id, index, refreshed=refreshed) for index in range(start, end)
        ],
        "next_cursor": next_cursor,
    }


class WorkflowExecutionFixtureState:
    def __init__(self) -> None:
        self.requested_cursors: list[str | None] = []
        self.refreshed = False


def install_workflow_execution_fixture(page: Page, session_id: SessionId) -> WorkflowExecutionFixtureState:
    state = WorkflowExecutionFixtureState()

    def handle_workflow_executions(route: Route) -> None:
        request_url = urlparse(route.request.url)
        if request_url.path != "/api/workflows/executions":
            route.continue_()
            return
        cursor = parse_qs(request_url.query).get("cursor", [""])[0]
        state.requested_cursors.append(cursor or None)
        page_number = int(cursor.removeprefix("virtua-workflow-page-")) if cursor else 0
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(workflow_execution_fixture_payload(session_id, page_number, refreshed=state.refreshed)),
        )

    page.route("**/api/workflows/executions**", handle_workflow_executions)
    return state


GLOBAL_SEARCH_FIXTURE_ITEM_COUNT = 200
GLOBAL_SEARCH_FIXTURE_PAGE_SIZE = 20


# lint: primitive-type-exempt - independent fixture scenario identity, not a production identifier
def global_search_fixture_result(session_id: str, query: str, index: int) -> dict[str, object]:
    message_id = f"00000000-0000-4000-9300-{index + 1:012d}"
    user_id = "00000000-0000-4000-9400-000000000001"
    return {
        "message": {
            "id": message_id,
            "role": "user",
            "parts": [{"type": "text", "text": f"virtua-search-{query}-{index:03d}"}],
            "session_id": session_id,
            "user_id": user_id,
            "parent_chat_message_id": None,
            "created_at": f"2026-02-01T00:{index // 60:02d}:{index % 60:02d}Z",
        },
        "snippet": f"virtua-search-{query}-{index:03d}",
        "session_id": session_id,
        "session_title": "Virtua search fixture",
    }


# lint: primitive-type-exempt - independent fixture scenario identity, not a production identifier
def global_search_fixture_payload(session_id: str, query: str, offset: int, limit: int) -> dict[str, object]:
    start = min(offset, GLOBAL_SEARCH_FIXTURE_ITEM_COUNT)
    end = min(start + limit, GLOBAL_SEARCH_FIXTURE_ITEM_COUNT)
    return {
        "results": [global_search_fixture_result(session_id, query, index) for index in range(start, end)],
        "total_count": GLOBAL_SEARCH_FIXTURE_ITEM_COUNT,
        "offset": offset,
        "limit": limit,
    }


# lint: primitive-type-exempt - independent fixture scenario identity, not a production identifier
def install_global_search_fixture(page: Page, session_id: str) -> None:
    def handle_global_search(route: Route) -> None:
        request_body = json.loads(route.request.post_data or "{}")
        query_terms = request_body.get("q", [])
        query = "-".join(str(term) for term in query_terms)
        offset = int(request_body.get("offset", 0))
        limit = int(request_body.get("limit", GLOBAL_SEARCH_FIXTURE_PAGE_SIZE))
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(global_search_fixture_payload(session_id, query, offset, limit)),
        )

    page.route("**/api/sessions/search", handle_global_search)


MODEL_CATALOG_FIXTURE_ITEM_COUNT = 200
MODEL_CATALOG_FIXTURE_SAVED_ONLY_COUNT = 100


def model_catalog_fixture_item(index: int) -> dict[str, object]:
    available = index >= MODEL_CATALOG_FIXTURE_SAVED_ONLY_COUNT
    canonical_model_key = f"mk1:virtua-model-{index:03d}:fixture"
    model_match_key = f"mm1:virtua-model-{index:03d}"
    item: dict[str, object] = {
        "canonical_model_key": canonical_model_key,
        "model_match_key": model_match_key,
        "display_name": f"virtua-model-{index:03d}",
        "available": available,
        "provider_appearances": [],
    }
    if available:
        item["provider_appearances"] = [
            {
                "provider_id": "virtua-fixture-provider",
                "provider_name": "Virtua fixture",
                "wire_model_id": f"virtua-model-{index:03d}",
                "provider_local_id": f"virtua-model-{index:03d}",
                "available": True,
                "running": False,
                "model_match_key": model_match_key,
            }
        ]
    else:
        item["annotation"] = {"notes": f"saved annotation {index:03d}", "favorite": index % 2 == 0}
    return item


def model_catalog_fixture_payload() -> dict[str, object]:
    return {
        "items": [model_catalog_fixture_item(index) for index in range(MODEL_CATALOG_FIXTURE_ITEM_COUNT)],
        "label_definitions": [],
        "label_group_definitions": [],
        "label_usage_counts": [],
        "partial_errors": [],
        "annotation_merge_candidates": [],
    }


def install_model_catalog_fixture(page: Page) -> None:
    def handle_model_catalog(route: Route) -> None:
        request_url = urlparse(route.request.url)
        if request_url.path != "/api/models/catalog":
            route.continue_()
            return
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(model_catalog_fixture_payload()),
        )

    page.route("**/api/models/catalog", handle_model_catalog)


CHAT_SESSION_FIXTURE_ITEM_COUNT = 200
CHAT_SESSION_FIXTURE_PAGE_SIZE = 10


def chat_session_fixture_item(index: int) -> dict[str, object]:
    session_id = f"00000000-0000-4000-8000-{index + 1:012d}"
    return {
        "id": session_id,
        "user_id": "00000000-0000-4000-9000-000000000001",
        "title": f"Virtua session {index:03d}",
        "created_at": "2026-01-02T03:04:05Z",
        "last_activity": f"2026-01-02T03:{index // 60:02d}:{index % 60:02d}Z",
        "revision": 1,
        "metadata": {"message_count": index % 7, "models_used": None},
        "preview": f"Session preview {index:03d} " + ("with extra content " * (index % 4)),
    }


def chat_session_fixture_payload(page_number: int, first_session_id: SessionId | None = None) -> dict[str, object]:
    start = page_number * CHAT_SESSION_FIXTURE_PAGE_SIZE
    end = min(start + CHAT_SESSION_FIXTURE_PAGE_SIZE, CHAT_SESSION_FIXTURE_ITEM_COUNT)
    sessions = [chat_session_fixture_item(index) for index in range(start, end)]
    if page_number == 0 and first_session_id is not None:
        sessions[0]["id"] = str(first_session_id)
    return {
        "sessions": sessions,
        "page": page_number,
        "limit": CHAT_SESSION_FIXTURE_PAGE_SIZE,
        "has_more": end < CHAT_SESSION_FIXTURE_ITEM_COUNT,
        "next_page": page_number + 1 if end < CHAT_SESSION_FIXTURE_ITEM_COUNT else None,
        "total_count": CHAT_SESSION_FIXTURE_ITEM_COUNT,
    }


def install_chat_session_fixture(page: Page, first_session_id: SessionId | None = None) -> None:
    def handle_chat_sessions(route: Route) -> None:
        request_url = urlparse(route.request.url)
        if request_url.path != "/api/sessions" or route.request.method != "GET":
            route.continue_()
            return
        page_number = int(parse_qs(request_url.query).get("page", ["0"])[0])
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(chat_session_fixture_payload(page_number, first_session_id)),
        )

    page.route("**/api/sessions**", handle_chat_sessions)
