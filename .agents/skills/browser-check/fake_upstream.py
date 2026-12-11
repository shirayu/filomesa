"""Small deterministic OpenAI-compatible upstream for agent checks."""

from __future__ import annotations

import argparse
import asyncio
import json
from collections.abc import AsyncIterator

import uvicorn
from contract import FakeScenario
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

MODEL_ID = "fake-check-model"
DECISION_MODEL_ID = "fake-decision-model"


def _answer(question: dict[str, object]) -> dict[str, object]:
    """Deterministic typed answer: the first option or lowest-but-one level leads, yes is 0.8."""
    kind = question["type"]
    criteria = question.get("criteria")
    if kind == "choice" and isinstance(criteria, dict):
        options = list(criteria)
        rest = 0.25 / max(1, len(options) - 1)
        probabilities = {option: (0.75 if index == 0 else rest) for index, option in enumerate(options)}
        return {"type": "choice", "choice": options[0], "probabilities": probabilities}
    if kind == "score" and isinstance(criteria, list):
        levels = len(criteria)
        weights = [1.0 if index == levels - 1 else 0.5 for index in range(levels)]
        total = sum(weights)
        probabilities = [weight / total for weight in weights]
        return {
            "type": "score",
            "score": sum(index * probability for index, probability in enumerate(probabilities)),
            "legend": {str(index): str(text) for index, text in enumerate(criteria)},
            "probabilities": {str(index): probability for index, probability in enumerate(probabilities)},
        }
    return {"type": "noul", "noul": 0.8}


def _record(received: list[dict[str, object]], path: str, body: dict[str, object]) -> None:
    """Keep an inference request for `/received` and log one line so a retained fake.log shows it after the run."""
    received.append({"path": path, "body": body})
    print(f"INFERENCE {path} model={body.get('model')}", flush=True)


def create_app(scenario: FakeScenario = FakeScenario.NORMAL) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None)
    running_models: set[str] = set()
    received: list[dict[str, object]] = []

    @app.get("/health")
    async def health() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]  # FastAPI discovers route handlers
        return {"status": "ok", "scenario": scenario.value}

    @app.get("/v1/models")
    async def models() -> Response:  # pyright: ignore[reportUnusedFunction]  # FastAPI discovers route handlers
        if scenario is FakeScenario.MALFORMED_RESPONSE:
            return Response(content=b'{"data":', media_type="application/json")
        data: list[dict[str, object]] = [{"id": MODEL_ID, "object": "model", "created": 0, "owned_by": "browser-check"}]
        if scenario is FakeScenario.DECISION:
            data.append(
                {
                    "id": DECISION_MODEL_ID,
                    "object": "model",
                    "created": 0,
                    "owned_by": "browser-check",
                    "architecture": {"input_modalities": ["text"], "output_modalities": ["decisions"]},
                }
            )
        return JSONResponse({"object": "list", "data": data})

    @app.post("/v1/systemone")
    async def system_one(request: Request) -> Response:  # pyright: ignore[reportUnusedFunction]  # FastAPI discovers route handlers
        body = await request.json()
        _record(received, "/v1/systemone", body)
        answers = {question_id: _answer(question) for question_id, question in body["questions"].items()}
        return JSONResponse({"answers": answers, "usage": {"input_tokens": 42, "output_tokens": 0}})

    @app.get("/received")
    async def received_requests() -> list[dict[str, object]]:  # pyright: ignore[reportUnusedFunction]  # FastAPI discovers route handlers
        """Inference requests in arrival order, so a check can prove which calls an action did or did not make."""
        return received

    @app.get("/running")
    async def running() -> dict[str, list[dict[str, str]]]:  # pyright: ignore[reportUnusedFunction]  # FastAPI discovers route handlers
        return {"running": [{"model": model_id, "state": "running"} for model_id in sorted(running_models)]}

    @app.get("/upstream/{model_id}/")
    async def load_model(model_id: str) -> Response:  # pyright: ignore[reportUnusedFunction]  # FastAPI discovers route handlers
        if model_id != MODEL_ID:
            return Response(status_code=404)
        running_models.add(model_id)
        return JSONResponse({"status": "ok"})

    @app.post("/api/models/unload/{model_id}")
    async def unload_model(model_id: str) -> Response:  # pyright: ignore[reportUnusedFunction]  # FastAPI discovers route handlers
        if model_id != MODEL_ID:
            return Response(status_code=404)
        running_models.discard(model_id)
        return JSONResponse({"status": "ok"})

    @app.get("/api/events")
    async def model_events(request: Request) -> StreamingResponse:  # pyright: ignore[reportUnusedFunction]  # FastAPI discovers route handlers
        async def stream_status() -> AsyncIterator[bytes]:
            while not await request.is_disconnected():
                models_json = json.dumps(
                    [{"id": model_id, "state": "ready"} for model_id in sorted(running_models)],
                    separators=(",", ":"),
                )
                envelope = json.dumps(
                    {"type": "modelStatus", "data": models_json},
                    separators=(",", ":"),
                )
                yield f"data: {envelope}\n\n".encode()
                await asyncio.sleep(1)

        return StreamingResponse(stream_status(), media_type="text/event-stream")

    @app.get("/{name}.png")
    async def image_probe(name: str) -> Response:  # pyright: ignore[reportUnusedFunction]  # FastAPI discovers route handlers
        # Any request reaching this probe means the browser fetched an external Markdown image.
        print(f"IMAGE_PROBE_HIT {name}.png", flush=True)
        return Response(content=b"", media_type="image/png")

    @app.post("/v1/chat/completions")
    async def chat_completions(request: Request) -> Response:  # pyright: ignore[reportUnusedFunction]  # FastAPI discovers route handlers
        body = await request.json()
        _record(received, "/v1/chat/completions", body)
        model = body.get("model", MODEL_ID)
        if not body.get("stream", False):
            return JSONResponse(
                {
                    "id": "fake-completion",
                    "object": "chat.completion",
                    "created": 0,
                    "model": model,
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": "Deterministic fake response."},
                            "finish_reason": "stop",
                        }
                    ],
                }
            )
        if scenario is FakeScenario.DELAY:
            await asyncio.sleep(0.5)

        completion_id = "fake-completion"
        created = 0

        async def stream() -> AsyncIterator[bytes]:
            def chunk(delta: dict[str, str], finish_reason: str | None = None) -> bytes:
                payload = {
                    "id": completion_id,
                    "object": "chat.completion.chunk",
                    "created": created,
                    "model": model,
                    "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
                }
                return ("data: " + json.dumps(payload, ensure_ascii=False) + "\n\n").encode()

            yield chunk({"role": "assistant"})
            yield chunk({"content": "Deterministic fake response."})
            if scenario is FakeScenario.MARKDOWN_IMAGES:
                # Images point at this upstream, which is a different origin from the application.
                yield chunk({"content": f"\n\n![external]({request.base_url}external.png)"})
                yield chunk({"content": f"\n\n![relative](//{request.url.netloc}/relative.png)"})
            if scenario is FakeScenario.MIDSTREAM_ERROR:
                yield b"data: {malformed-stream\n\n"
                return
            yield chunk({}, "stop")
            yield b"data: [DONE]\n\n"

        return StreamingResponse(stream(), media_type="text/event-stream")

    return app


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--scenario", choices=[scenario.value for scenario in FakeScenario], default="normal")
    args = parser.parse_args()
    uvicorn.run(create_app(FakeScenario(args.scenario)), host=args.host, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
