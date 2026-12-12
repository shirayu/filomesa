# Provider Streaming Contract

Provider interfaces carry SDK independent typed chat events internally. The use
case consumes those events directly, and the API presentation boundary
serializes them to the existing SSE wire format. The event contract stays
closed: adding a payload shape requires a typed event field, with no opaque
fallback payload.

The domain `ProviderContentStreamNormalizer`
(`filomesa/domain/services/provider_content.py`), which the OpenAI-compatible
adapter applies with one instance per stream choice, recognizes only leading
`<think>` and `<thought>` blocks, including consecutive blocks before answer
text and tags that cross chunk boundaries. It holds a
partial opening tag until it can classify it, and holds a recognized block
until the matching closing tag arrives. Closed blocks become
`reasoning_content`; an incomplete opening candidate or unclosed block returns
unchanged to `content` when the stream completes or reports a provider error.
The held text can delay visible reasoning or answer content. At Stop or stream
cancellation, the normalizer's held text remains available to the existing
partial-persistence path as answer content; this does not add a new persistence
guarantee for external client disconnects.

Streaming code must provide per-read timeout behavior for upstream iterators.
The timeout is a stalled-stream guard, not just a whole-request deadline. A
plain `async for` over an upstream iterator is not allowed, since a silently
stalled connection would otherwise block the event loop indefinitely; this is
enforced by `scripts/lint/py/providers/check_raw_provider_async_for.py`,
`scripts/lint/py/providers/check_structured_streaming_errors.py`, and
`scripts/lint/py/providers/check_provider_contract_tests.py`. Tests must cover stalled upstream
reads, terminal error behavior, and cancellation-safe upstream close
acknowledgement for every provider adapter in the provider inventory.

The OpenAI-compatible chat adapter treats a non-null `finish_reason` in any
received choice as the completion marker. EOF before that marker, including
EOF before the first chunk, and a connection failure while reading the stream
are terminal provider stream interruptions. The adapter reports their phase
and received chunk count while preserving any partial answer for the existing
failed-stream settlement path. A timeout remains a timeout, and cancellation
continues to propagate without a provider failure event.

For providers with model management, the OpenAI-compatible adapter performs one
best-effort `/running` lookup immediately before the first upstream stream read.
When the requested provider-local model is `starting`, the adapter uses the
configured model-load timeout and records `timeout_kind: "model_load"` in a
terminal timeout context. Other states, an absent model, unsupported management,
or a failed lookup use the normal first-token timeout. The lookup is not polled;
its failure never prevents the chat request from proceeding.

Only the llama-swap provider interprets its id-less, model-less,
reasoning-only loading envelope as a loading event. Its adapter keeps a bounded
per-stream line candidate and publishes only a queue position after the
upstream text confirms the complete value. Provider banners, model names,
remarks, and reasoning fragments are discarded at that boundary. Loading
events do not count as answer chunks or produce first-token metadata.
