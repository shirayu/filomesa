"""Browser coverage for temporary media upload and pending deletion."""

from __future__ import annotations

import json
from uuid import uuid4

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.auth_helpers import get_page_csrf_headers, login_as_user
from tests.factories import validate_json_array, validate_json_object

_ONE_PIXEL_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c63f8cfc0f01f00050001ff89993d1d0000000049454e44ae426082"
)
_MODEL_ID = "e2e-media-lifecycle-model"


def _install_model_route(page: Page) -> None:
    page.route(
        "**/api/models",
        lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(
                {
                    "models": [
                        {
                            "id": _MODEL_ID,
                            "name": "Media lifecycle E2E model",
                            "created": 0,
                            "object": "model",
                            "owned_by": "e2e",
                            "provider": "e2e-provider",
                            "provider_name": "E2E provider",
                            "model_family": "e2e",
                            "canonical_model_key": "mk1:e2e-media-lifecycle-model:aaaaaaaa",
                            "model_match_key": "mm1:e2e-media-lifecycle-model",
                            "capabilities": {},
                            "supports_model_management": False,
                        }
                    ],
                    "partial_errors": None,
                }
            ),
        ),
    )


def _read_user_media(page: Page, frontend_url: str) -> list[dict[str, object]]:
    items: list[dict[str, object]] = []
    cursor: str | None = None
    while True:
        params: dict[str, str | float | bool] = {"limit": "100"}
        if cursor is not None:
            params["cursor"] = cursor
        response = page.request.get(
            f"{frontend_url}/api/media",
            params=params,
            headers=get_page_csrf_headers(page),
            timeout=15_000,
        )
        assert response.ok, f"Media list readback failed with status {response.status}: {response.text()}"
        payload = validate_json_object(response.json())
        items.extend(validate_json_object(item) for item in validate_json_array(payload["items"]))
        next_cursor = payload.get("next_cursor")
        if next_cursor is None:
            return items
        assert isinstance(next_cursor, str)
        cursor = next_cursor


def _cleanup_uploaded_media(page: Page, frontend_url: str, asset_ids: list[str]) -> None:
    if not asset_ids:
        return
    response = page.request.post(
        f"{frontend_url}/api/media/pending/deletions",
        data={"media_asset_ids": asset_ids},
        headers=get_page_csrf_headers(page),
        timeout=15_000,
    )
    assert response.ok, f"Pending media cleanup failed with status {response.status}: {response.text()}"


@pytest.mark.e2e
def test_temporary_media_upload_pending_delete_and_readback(
    page: Page,
    request: pytest.FixtureRequest,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
) -> None:
    """Upload one unsent image and delete that same temporary asset through the media page."""
    asset_ids: list[str] = []
    request.addfinalizer(lambda: _cleanup_uploaded_media(page, frontend_url, asset_ids))
    _install_model_route(page)
    chat_requests: list[str] = []
    page.on(
        "request",
        lambda api_request: (
            chat_requests.append(api_request.url) if "/api/chat/completions" in api_request.url else None
        ),
    )
    login_as_user(page, frontend_url, worker_test_user_credentials)
    page.goto(f"{frontend_url}/chat?model={_MODEL_ID}")

    filename = f"media-lifecycle-{uuid4().hex}.png"
    with page.expect_response(
        lambda response: response.request.method == "POST" and response.url.endswith("/api/media/uploads"),
        timeout=30_000,
    ) as upload_info:
        page.get_by_test_id("file-attachment-input").set_input_files(
            {"name": filename, "mimeType": "image/png", "buffer": _ONE_PIXEL_PNG}
        )
    upload_response = upload_info.value
    assert upload_response.ok, f"Media upload failed with status {upload_response.status}: {upload_response.text()}"
    upload_payload = validate_json_object(upload_response.json())
    media_asset_id = upload_payload.get("media_asset_id")
    assert isinstance(media_asset_id, str)
    asset_ids.append(media_asset_id)

    composer_attachments = page.locator("[data-composer-attachment-index='0']")
    expect(composer_attachments).to_be_visible()
    assert not chat_requests, "The composer upload must remain unsent."

    uploaded_item = next(
        (item for item in _read_user_media(page, frontend_url) if item.get("media_asset_id") == media_asset_id),
        None,
    )
    assert uploaded_item is not None
    assert uploaded_item["status"] == "temporary"

    media_page = page.context.new_page()
    media_page.goto(f"{frontend_url}/media")
    uploaded_row = media_page.get_by_test_id("virtua-media-table-row").filter(has_text=filename)
    expect(uploaded_row).to_be_visible()
    expect(uploaded_row).to_have_attribute("data-media-asset-id", media_asset_id)
    with media_page.expect_response(
        lambda response: response.request.method == "POST" and response.url.endswith("/api/media/pending/deletions"),
        timeout=15_000,
    ) as deletion_info:
        uploaded_row.get_by_test_id("media-delete-button").click()
        media_page.get_by_test_id("intent-alert-dialog-primary-action").click()

    deletion_response = deletion_info.value
    assert deletion_response.ok, f"Pending media deletion failed with status {deletion_response.status}"
    deletion_request = validate_json_object(deletion_response.request.post_data_json)
    assert validate_json_array(deletion_request["media_asset_ids"]) == [media_asset_id]
    deletion_payload = validate_json_object(deletion_response.json())
    assert validate_json_array(deletion_payload["deleted_asset_ids"]) == [media_asset_id]
    expect(uploaded_row).not_to_be_visible()

    remaining_item = next(
        (item for item in _read_user_media(page, frontend_url) if item.get("media_asset_id") == media_asset_id),
        None,
    )
    assert remaining_item is None
    media_page.close()
