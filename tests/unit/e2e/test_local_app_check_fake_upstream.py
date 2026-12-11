"""Tests for the deterministic fake upstream fixture."""

# pyright: reportMissingImports=false
# pyright: reportUnknownVariableType=false
# pyright: reportUnknownMemberType=false
# pyright: reportUnknownArgumentType=false

import pytest
from contract import FakeScenario
from fake_upstream import MODEL_ID, create_app
from fastapi.testclient import TestClient


def test_fake_upstream_exposes_expected_routes() -> None:
    app = create_app(FakeScenario.NORMAL)
    routes = {route.path for route in app.routes}

    assert {
        "/health",
        "/v1/models",
        "/v1/chat/completions",
        "/running",
        "/upstream/{model_id}/",
        "/api/models/unload/{model_id}",
        "/api/events",
    } <= routes
    assert MODEL_ID == "fake-check-model"


def test_fake_upstream_model_management_is_in_memory() -> None:
    with TestClient(create_app()) as client:
        assert client.get("/running").json() == {"running": []}
        assert client.get(f"/upstream/{MODEL_ID}/").status_code == 200
        assert client.get("/running").json() == {"running": [{"model": MODEL_ID, "state": "running"}]}
        assert client.post(f"/api/models/unload/{MODEL_ID}").status_code == 200
        assert client.get("/running").json() == {"running": []}
        assert client.get("/upstream/unknown-model/").status_code == 404
        assert client.post("/api/models/unload/unknown-model").status_code == 404


def test_fake_upstream_logs_one_line_per_inference_request(capsys: pytest.CaptureFixture[str]) -> None:
    with TestClient(create_app(FakeScenario.DECISION)) as client:
        client.post("/v1/chat/completions", json={"model": MODEL_ID, "stream": False, "messages": []})
        client.post("/v1/systemone", json={"model": "fake-decision-model", "questions": {}})
        client.get("/received")

    assert capsys.readouterr().out.splitlines() == [
        f"INFERENCE /v1/chat/completions model={MODEL_ID}",
        "INFERENCE /v1/systemone model=fake-decision-model",
    ]


def test_fake_upstream_records_inference_requests_in_arrival_order() -> None:
    with TestClient(create_app(FakeScenario.DECISION)) as client:
        assert client.get("/received").json() == []
        client.post("/v1/chat/completions", json={"model": MODEL_ID, "stream": False, "messages": []})
        client.post("/v1/systemone", json={"questions": {}})

        assert client.get("/received").json() == [
            {"path": "/v1/chat/completions", "body": {"model": MODEL_ID, "stream": False, "messages": []}},
            {"path": "/v1/systemone", "body": {"questions": {}}},
        ]


def test_fake_upstream_supports_non_streaming_chat_completions() -> None:
    with TestClient(create_app()) as client:
        response = client.post("/v1/chat/completions", json={"model": MODEL_ID, "stream": False})

    assert response.json() == {
        "id": "fake-completion",
        "object": "chat.completion",
        "created": 0,
        "model": MODEL_ID,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": "Deterministic fake response."},
                "finish_reason": "stop",
            }
        ],
    }


@pytest.mark.parametrize("scenario", list(FakeScenario))
def test_fake_upstream_scenario_contracts_are_deterministic(scenario: str) -> None:
    selected_scenario = FakeScenario(scenario)
    with TestClient(create_app(selected_scenario)) as client:
        health = client.get("/health")
        models = client.get("/v1/models")
        chat = client.post("/v1/chat/completions", json={"model": MODEL_ID, "stream": True})

    assert health.json() == {"status": "ok", "scenario": selected_scenario.value}
    if selected_scenario is FakeScenario.MALFORMED_RESPONSE:
        assert models.content == b'{"data":'
    else:
        assert models.json()["data"][0]["id"] == MODEL_ID
    assert chat.status_code == 200
    assert b"Deterministic fake response." in chat.content
    if selected_scenario is FakeScenario.MIDSTREAM_ERROR:
        assert b"{malformed-stream" in chat.content
    else:
        assert b"data: [DONE]" in chat.content
    if selected_scenario is FakeScenario.MARKDOWN_IMAGES:
        assert b"external.png" in chat.content
        assert b"//testserver/relative.png" in chat.content
