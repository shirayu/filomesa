"""Browser coverage for the mobile composer attachment ordering contract."""

import json
from typing import Any

import pytest
from playwright.sync_api import CDPSession, Page, Route, expect

from tests.e2e.auth_helpers import login_as_user
from tests.e2e.chat.test_stream_backed_acceptance import ensure_model_selected
from tests.factories import validate_json_array, validate_json_object

_ONE_PIXEL_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c63f8cfc0f01f00050001ff89993d1d0000000049454e44ae426082"
)
_MODEL_ID = "e2e-attachment-model"


def _install_chat_model_route(page: Page) -> None:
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
                            "name": "Attachment E2E model",
                            "created": 0,
                            "object": "model",
                            "owned_by": "e2e",
                            "provider": "e2e-provider",
                            "provider_name": "E2E provider",
                            "model_family": "e2e",
                            "canonical_model_key": "mk1:e2e-attachment-model:aaaaaaaa",
                            "model_match_key": "mm1:e2e-attachment-model",
                            "capabilities": {},
                            "supports_model_management": False,
                        }
                    ],
                    "partial_errors": None,
                }
            ),
        ),
    )
    page.route(
        "**/api/media/assets/*/content**",
        lambda route: route.fulfill(status=200, content_type="image/png", body=_ONE_PIXEL_PNG),
    )


def _install_attachment_routes(page: Page) -> list[str]:
    uploaded: list[str] = []
    # Uploads run concurrently, so IDs are keyed by file name, never by request arrival order.
    upload_ids = {
        b'filename="first.png"': "00000000-0000-4000-8000-000000000101",
        b'filename="second.png"': "00000000-0000-4000-8000-000000000102",
    }

    def handle_upload(route: Route) -> None:
        body = route.request.post_data_buffer or b""
        matched = [asset_id for marker, asset_id in upload_ids.items() if marker in body]
        assert len(matched) == 1, "upload body must name exactly one known file"
        asset_id = matched[0]
        uploaded.append(asset_id)
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(
                {
                    "media_asset_id": asset_id,
                    "expires_at": "2030-01-01T00:00:00Z",
                    "content_type": "image/avif",
                    "source_size_bytes": 1024,
                    "original_variant_size_bytes": 1024,
                    "processing_source": "raw",
                }
            ),
        )

    page.route("**/api/media/uploads", handle_upload)
    return uploaded


def _send_cdp(cdp: CDPSession, method: str, params: dict[str, object]) -> None:
    cdp.send(method, params)  # pyright: ignore[reportUnknownMemberType]


@pytest.mark.e2e
@pytest.mark.browser_context_args(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
def test_chat_composer_touch_reorder_preserves_payload_order(
    page: Page,
    frontend_url: str,
    test_user_credentials: dict[str, str],
) -> None:
    """A real browser touch gesture reorders handles without taking over the composer scroll surface."""
    _install_chat_model_route(page)
    uploaded = _install_attachment_routes(page)
    requests: list[dict[str, object]] = []

    def capture_chat_request(route: Route) -> None:
        payload = validate_json_object(route.request.post_data_json)
        requests.append(payload)
        route.abort()

    page.route("**/api/chat/completions", capture_chat_request)
    login_as_user(page, frontend_url, test_user_credentials)
    page.goto(f"{frontend_url}/chat?model={_MODEL_ID}")
    ensure_model_selected(page, f"Attachment E2E model ({_MODEL_ID})")

    file_input = page.locator("#file-attachment-input")
    file_input.set_input_files(
        [
            {"name": "first.png", "mimeType": "image/png", "buffer": _ONE_PIXEL_PNG},
            {"name": "second.png", "mimeType": "image/png", "buffer": _ONE_PIXEL_PNG},
        ]
    )

    handles = page.get_by_role("button", name="Reorder attachment 1")
    expect(handles).to_have_count(1, timeout=10_000)
    expect(page.get_by_role("button", name="Reorder attachment 2")).to_have_count(1, timeout=10_000)
    expect(page.locator("[data-composer-attachment-index='0']")).to_be_visible()
    expect(page.locator("[data-composer-attachment-index='1']")).to_be_visible()

    first_handle = page.get_by_role("button", name="Reorder attachment 1")
    second_item = page.locator("[data-composer-attachment-index='1']")
    first_box = first_handle.bounding_box()
    second_box = second_item.bounding_box()
    assert first_box is not None
    assert second_box is not None

    cdp = page.context.new_cdp_session(page)
    _send_cdp(
        cdp,
        "Input.dispatchTouchEvent",
        {
            "type": "touchStart",
            "touchPoints": [{"x": first_box["x"] + 20, "y": first_box["y"] + 20, "id": 1}],
        },
    )
    _send_cdp(
        cdp,
        "Input.dispatchTouchEvent",
        {
            "type": "touchMove",
            "touchPoints": [{"x": second_box["x"] + 20, "y": second_box["y"] + 20, "id": 1}],
        },
    )
    _send_cdp(cdp, "Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})

    expect(page.locator("[data-composer-attachment-index='0']").get_by_alt_text("second.png")).to_be_visible()
    expect(page.locator("[data-composer-attachment-index='1']").get_by_alt_text("first.png")).to_be_visible()

    page.get_by_role("textbox").last.fill("touch reorder")
    page.get_by_test_id("chat-send-button").click()
    assert sorted(uploaded) == sorted(
        [
            "00000000-0000-4000-8000-000000000101",
            "00000000-0000-4000-8000-000000000102",
        ]
    )
    assert requests
    request = requests[-1]
    messages = [validate_json_object(message) for message in validate_json_array(request["messages"])]
    content = validate_json_array(messages[-1]["content"])
    image_parts: list[dict[str, Any]] = []
    for raw_part in content:
        part = validate_json_object(raw_part)
        if part.get("type") == "image_url":
            image_parts.append(part)
    assert [part["image_url"]["url"] for part in image_parts] == [
        "00000000-0000-4000-8000-000000000102",
        "00000000-0000-4000-8000-000000000101",
    ]
