# Backend / Architecture / Providers / Stream Wire Contract

See [Providers](../providers.md) for the core adapter contract this page extends.

`/api/chat/completions` and persisted-message SSE use the OpenAI chunk shape plus one
extension: reasoning text travels in `delta.reasoning_content` (and
`message.reasoning_content` for non-streaming responses). `content` is always a string or null.

The chat SSE `model_loading` extension is app-owned and closed: `type` is the
required discriminator and `queue_position` is an optional non-negative
integer. It carries no provider text. This is a breaking change for external
SSE consumers that previously required `message`; consumers should render a
fixed loading label and may show the structured queue position.

The OpenAI-compatible adapter projects SDK chunks onto the declared provider-event fields before
validating the closed internal event. Unknown fields at the chunk, choice, delta, usage, and usage
detail levels are omitted; known fields still undergo normal type validation. Values inside
`JsonValue` fields remain provider payloads and pass through unchanged. Unknown field names are
logged as de-duplicated, bounded paths without their values. Internal event names such as `kind`,
`pending_content`, and `upstream_id` are not accepted as upstream fields. Unknown values do not
reach the SSE wire contract.

Provider-specific envelopes are normalized at the adapter boundary, per delta or message and
without branching on provider kind, because some providers mix field names per model:

- The adapter owns SDK/provider field names and content structures (the `reasoning` alias,
  list-shaped `content` with text and thinking chunks). It maps them to provider-neutral text
  pieces and rewrites the delta or message in place.
- The domain owns the provider-neutral merge in `normalize_delta_text`. It must not know SDK types,
  provider names, or provider field names.
- Precedence: the first non-empty reasoning field wins and candidates are never concatenated,
  because some gateways repeat the same text under both names. Text from list chunks is the
  fallback.
- Unsupported chunk types are ignored and logged, not silently dropped.
- Downstream readers (usecase, presentation, CLI, frontend) read only the canonical shape.

## Finish Reason

`FinishReason` (`generation_record.py`) is the closed vocabulary for why a generation ended: the
OpenAI-compatible values, the app-owned `aborted`, and `other`. `GenerationResult`, the workflow
stream event payloads, and the derived `when` field specs share this one enum, and the frontend
consumes the generated `FINISH_REASON` constants.

- The adapter owns normalizing provider input: values outside the vocabulary become `other` in the
  final `metadata` event and the original value is logged. The raw per-chunk `finish_reason` on the
  OpenAI chunk is passed through unchanged.
- The DB read conversion owns interpreting persisted values: out-of-vocabulary stored values are read
  as `other`. Reading never rewrites the stored JSON.
- Request bodies are strict: a value outside the vocabulary is rejected, not mapped.
- Workflow `when` conditions comparing `event.stream.finish_reason` against a raw provider value
  outside the vocabulary no longer match; compare against `other` instead.

Non-goals: no compatibility alias that re-emits `reasoning`; `reasoning_details` is left on the
delta untouched and its round trip is not part of this contract; interleaving order between
reasoning and answer chunks inside one list is not preserved.
