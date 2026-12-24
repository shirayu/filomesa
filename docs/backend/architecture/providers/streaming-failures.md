# Backend / Architecture / Providers / Streaming Failure and Cleanup

The OpenAI-compatible adapter keeps upstream SDK failures at the provider
boundary and exposes only provider-neutral application errors to the rest of
the system.

An `APIConnectionError` raised before the stream response is opened maps to the
existing `ChatErrorCode.MODEL_UNAVAILABLE` contract and serializes as
`model_error`. Once a response stream is open, an `APIConnectionError` while
reading it maps to `ExternalApiErrorCode.OPENAI_STREAM_INTERRUPTED` with the
read phase and received chunk count. `APITimeoutError` is evaluated first
because it is a connection-error subtype; it remains the existing timeout
contract. Other `APIError` values remain API errors. Raw transport errors and
unknown exceptions outside the SDK boundary remain internal errors rather than
being inferred from exception text.

A 503 is attributed to an upstream pause (`ChatErrorCode.INFERENCE_PAUSED`,
serialized as `model_error`) only when all of these hold: the provider has
confirmed the pause for the requested provider-local model through its event
stream, and the response is the OpenAI-compatible JSON envelope whose message is
the upstream pause message. Any other 503, the `text/plain` and HTML bodies
(selected by the client's `Accept`, which the adapter does not send), and peer
models keep the generic API error classification; the message text alone never
decides. A structured OpenAI SDK `NotFoundError` with status 404 maps to
`ChatErrorCode.MODEL_UNAVAILABLE`, which covers llama-swap's model-not-found
response. A 400 remains a generic API error unless an existing payload and
request-shape classifier recognizes a narrower contract; text containing
"model" does not change its classification.

The classification applies before the upstream stream starts and while chunks
are being read. Once an SSE response has started, an application error frame is
followed by `[DONE]`; the HTTP status is not changed. For a persisted session the
error frame is held back until the failure is settled: a saved failure sends its
persistence metadata, including the new session revision, before the error frame,
and a fallback settlement sends no metadata. Normal stream completion
requires a non-null `finish_reason` chunk before provider EOF. EOF before that
marker uses the same `OPENAI_STREAM_INTERRUPTED` error code as a stream-time
connection failure.

When a llama-swap loading event is received but no generation output begins
before EOF, the phase is `provider_load_eof`. The frontend explains that the
provider closed during model loading and directs the user to provider logs.
Role-only chunks and loading events do not count as generation output. Once
content, reasoning, refusal, audio, or tool output begins, a later EOF remains
`provider_eof`, even if another loading event follows. This phase records only
the observed ordering; it does not identify a schema or configuration cause.

Provider stream cleanup is bounded and best-effort. Synchronous and awaited
cleanup failures are logged without replacing the primary provider failure.
`asyncio.CancelledError` continues to propagate, so client cancellation is not
converted into a model failure or an artificial terminal frame.

## Context Overflow Diagnostics

A context-size failure may carry two optional public context keys, `prompt_length` and `context_limit`, both
measured in tokens. They are provider-neutral names: the upstream field names stay inside the adapter, and the
names avoid the word `token` because frontend redaction treats such keys as sensitive.

- The only source is the structured integer fields of the llama.cpp `exceed_context_size_error` payload.
  Error message text is never parsed, so OpenAI and LiteLLM style overflows are classified without numbers.
- Both values must be positive integers (not booleans, strings, or floats). If either is missing or invalid,
  both are omitted; one is never published alone.
- `streaming_error.py` owns the allowed SSE context keys and their value shapes. The frontend validates received
  frames with constants generated from that definition instead of keeping its own key list.
