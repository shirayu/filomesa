# System One API

`POST /api/systemone` lets an authenticated caller ask a decision model typed
questions about a `state` and receive one typed answer per question. It is a
dedicated API, not an OpenAI Chat Completions extension: decision models produce
no chat text, and forcing their output into assistant messages would lose answer
types and probabilities.

## Contract Ownership

The Python request and response models are the source of truth and are exposed
through OpenAPI and the generated frontend client. This page records intent and
semantics only; field lists live in the generated schema.

- Authentication is the same session or API-key authentication as other `/api`
  routes.
- The endpoint is stateless and non-streaming. Nothing is stored as a chat session
  or message; callers that want history persist it themselves.
- The `model` must be a provider-qualified model whose `decision_output`
  capability is `supported` (llama-swap `v278` or later; see
  [llama-swap Eligibility](../backend/architecture/providers/llama-swap.md)).
  Other models, and models with unknown capability, are rejected with the
  application error contract before any upstream call.

## Questions And Answers

Questions are keyed by caller-chosen IDs and answered independently. The question
`type` is a closed vocabulary and each answer has the same type as its question.

- `choice`: 2 or more options; the answer holds the selected option and a
  probability for every option.
- `score`: 2 to 10 ordered levels, lowest first; the answer holds a fractional
  expected level (it can fall between two levels) and a legend and probability per
  level in level order.
- `noul`: yes/no judgement; the answer holds the probability that it is true.

Probabilities and `confidence` are the decision model's values, scaled by
temperatures stored in the model file. They are not calibrated for the caller's
data; any decision threshold belongs to the calling application.

## State And Images

`state` accepts text or any JSON value. The use case turns every non-string value
into deterministic JSON text before the provider call, so the upstream `state` is
always a string. Message-shaped JSON, including embedded `image_url` or
`input_audio` objects, is plain data and never becomes upstream media.

Images are the only media input. `images` lists IDs of the caller's own uploaded
image assets (upload through the media upload API first, then reference the returned
`media_asset_id`). The use case resolves each asset owner-scoped, rejects other
purposes and deleted or quarantined assets, applies the per-request count and
total-size limits, and requires the model's `image_input` capability. Only the
resolved bytes reach the provider adapter, which sends them as data URLs. Raw data
URLs, remote URLs, and audio are not accepted.

## Response Trust Boundary

The provider adapter decodes the upstream body structurally. The use case then
checks it against the submitted questions: the exact question-ID set, matching
answer types, selected option membership, exact option probability keys, level
counts, a score inside the level range, and distributions summing to one within the
fixed serialization tolerance owned by the domain contract. Any mismatch is an
upstream-response error and no partial answer is returned.

Upstream rejections (invalid request, non-decision model, missing multimodal
projector) and timeouts use the existing provider error mapping.

## Chat Decision Action

The Web UI calls this API from the Decision composer, which a chat session shows
when its content is Decision content, and then saves the request and typed
result as a `decision_input` / `decision_output` message pair on the active
branch; see [Chat Decision Action](../frontend/architecture/chat/decision.md) and
[Entities](../backend/architecture/entities.md). The endpoint itself stays
stateless. Chat history is never sent as `state` implicitly. A later ordinary
chat request never carries the pair, and any explanation of a result is
produced by the chat model, not by the decision model.

## Example

Upload an image through the media upload API, then reference the returned
`media_asset_id`:

```json
{
  "model": "llama/decider",
  "state": "The document was received by the accounting team this morning.",
  "images": ["6f1c2a9e-3b1d-4f0e-9a52-0c7d1e8b4a10"],
  "questions": {
    "has_table": {"type": "noul", "instructions": "Does the image contain a table?"}
  }
}
```

```json
{
  "model": "llama/decider",
  "answers": {"has_table": {"type": "noul", "noul": 0.91}},
  "usage": {"input_tokens": 239, "output_tokens": 0}
}
```
