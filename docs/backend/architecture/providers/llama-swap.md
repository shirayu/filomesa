# Backend / Architecture / Providers / llama-swap Eligibility

See [Providers](../providers.md) for the core adapter contract this page extends.

## Version Eligibility

llama-swap integration (config readback, the draft-test compatibility result, and
runtime performance telemetry) supports release `v278` and later. `v278` is the
first release whose `/api/performance` returns `devices` plus `series`; earlier
releases return a different `gpu_stats`/`sys_stats` shape that the adapter no
longer parses. The domain version policy is the single owner of
the minimum and of the comparison: only an ASCII `v` followed by decimal digits is
comparable, and any other value (development tag, fork build, missing, empty, wrong
type) is `unknown`, never guessed from tool shapes. The `/api/version` `version`
field is the only input; `commit` and `build_date` are neither kept nor displayed.
Clients render the backend-provided eligibility and minimum and never duplicate the
threshold.

The unsaved-draft test returns the model-list outcome and the version eligibility
as independent results, so an unsupported version does not turn a working model
list into a failure, and a failed model list does not hide a known version. For
llama-swap, expected probe failures (timeout, upstream unavailable, malformed
response) are structured HTTP 200 outcomes; request validation, authorization,
provider-not-found, and non-llama-swap probe failures keep the existing HTTP error
contract. The draft check performs no config readback and persists nothing.

Provider saving is never blocked by eligibility. Only the saved config readback is
skipped: it reports `unsupported_version` below the minimum and `schema_unknown`
for an unknown version, and does not call the MCP endpoint in either case.

## Decision Output

`decision_output` is `supported` only when `architecture.output_modalities` contains
`decisions` (llama-swap v278 and later); the model produces typed decisions instead of
chat text and must not be offered to normal chat. Absent or malformed provider metadata
and the LiteLLM fallback leave it `unknown`, which is never treated as decision-capable.

Decision models are served through the provider's typed-decision call (`complete_system_one`):
the adapter owns the upstream wire shape and structural decoding, and the use case owns
request-relative validation. See [System One API](../../../cross-cutting/system-one-api.md).

## Health-Check Timeout

llama-swap's `healthCheckTimeout` bounds model startup. When the model's health
check reports loading progress, llama-swap restarts the countdown each time the
progress value changes, so the limit bounds the time without progress. When it
reports none, the limit bounds the whole startup. Choose the value accordingly, and
keep the Provider's `stream_model_load_timeout_seconds` above it with margin.

## llama-swap cold starts

llama-swap's `sendLoadingState` is an external YAML setting and defaults to
`false`. For streaming chat requests, enabling it sends loading progress in the
reasoning field while the requested model is starting, so the proxy and chat UI
can distinguish an expected cold start from a silent stalled stream. Create and
Edit stage the proxy-owned model-load timeout and use the draft-test contract to
check the current form values without persistence. Provider Info is the owner
of the saved llama-swap readback: for administrators it displays the upstream
version, `healthCheckTimeout`, global `sendLoadingState`, model-level overrides,
and the generated app-owned recommendation. The recommendation keeps the saved
model-load timeout, the app baseline, and upstream health timeout as separate
values. Its timeout status compares the saved value with the app baseline; it
does not infer a dynamic upstream margin. Its loading-state status compares the
observed upstream value with the app recommendation `Enabled`. When the
upstream snapshot is unavailable, the app baseline and `Enabled` recommendation
remain known while observed values are unavailable. Other authenticated users retain
runtime status access but do not call the readback endpoint.

For chat SSE, llama-swap loading frames are normalized to the app-owned
`model_loading` event. Only a confirmed queue position may cross the boundary;
raw `reasoning_content` loading text is never exposed to chat consumers. Other
OpenAI-compatible providers keep ordinary reasoning semantics for the same
chunk shape. The `model_loading` event requires `type` and optionally carries
`queue_position`; its former free-text `message` field has been removed.

The model-load timeout is distinct from `stream_first_token_timeout_seconds`, which
remains the normal stalled-stream guard when a model is not identified as
loading. Streaming runtime behavior is defined in
[Provider Streaming Contract](streaming-contract.md).

After changing the YAML, restart llama-swap or perform its supported configuration
reload before validating with a streaming request. The readback is observational:
an unavailable snapshot must not block Provider CRUD or chat, and an authorization
failure is shown separately from an upstream unavailable result. Create and Edit
do not request a saved snapshot before the Provider has been saved. The UI does
not edit or reload the external YAML.

Cancellation should stop upstream work and still allow required persistence or
cleanup to complete through bounded, documented mechanisms. Provider adapters
own upstream stream close acknowledgement; callers may cancel the response, but
the adapter must still wait for upstream close through a bounded cancellation
barrier before propagating cancellation.

Streaming adapters serialize adapter-generated application errors with a stable
error type derived from the application code. Image-input validation uses
`validation_error`; it must not inherit the timeout label used by older generic
`AppException` handling. Provider iterator failures that occur outside the
adapter-owned SDK boundary remain lifecycle errors for the streaming use case
and are not reclassified from provider message text.

See [Streaming Failure and Cleanup](streaming-failures.md) for the closed SDK
exception classification and cleanup precedence, and [Stream Wire Contract](stream-wire-contract.md)
for the SSE delta shape.

## Observable Catalog Identity

The `/api/events` `modelStatus` snapshot is not the `/v1/models` projection. The
adapter compares only the model set by `(peerID, id)` and each entry's `name`,
`description`, `unlisted`, `aliases`, `capabilities`, and `context_length`, with
omitted optional collections normalized to empty and ordering ignored. Runtime
fields (`state`, `readySince`, `uptimeMs`, loading progress/message) are used
only for the ready-ID and startup projections. Malformed snapshots, including duplicate
composite keys, are ignored and do not consume the per-connection initialization.

Each upstream connection starts with no previous identity, so its first valid
snapshot requires a catalog refresh. Metadata-only changes, modality changes that
preserve rendered capability flags, alias inclusion policy, selectors, and
profile-only entries are not observable here; they are picked up by the next
supported change, a reconnect, manual refresh, or ordinary query refetch. The
backend TTL only bounds cache retention at request time and does not push a
refresh to clients. The pinned upstream source reference for these status-event
fields is `mostlygeek/llama-swap` at commit `163fd1df4a00a7311c98f7b07c5eb44f91d75ae7`,
which the status-event parser tests cite. The generated `/v1/models` and
performance JSON Schema snapshots under `config/schema/` are a separate
reference: each records the llama-swap commit it was generated from in
`_meta.source_repo_commit`.

## Startup Status

Only upstream state `starting` is startup; peer entries with an empty state are
neither starting nor ready. The status parser projects each starting entry's optional
`loadingProgress` (a 0..1 fraction, used unscaled) and `loadingMessage`. Both are
optional across supported releases: a non-number, boolean, non-finite, or out-of-range
progress becomes unknown, and an absent or non-string message becomes null, without
discarding the entry or the valid catalog snapshot. A starting entry whose
provider-local ID is also ready is dropped; remaining starting entries sharing a
provider-local ID select the one with the smallest `peerID` as a whole, so public
loading IDs stay unique without rejecting valid catalog identities.

This is separate from chat waiting and from pending load/unload API operations. No
ETA, history, or inferred progress is produced for other providers.

## Embeddings Capability

`embeddings` is a separately declared capability: llama-swap's literal
`capabilities.embeddings` boolean maps to `supported`/`unsupported`, while a
missing, null, or non-boolean value (and any provider that does not declare it)
is `unknown`. It is independent of architecture validity and the LiteLLM
fallback. It exists only to keep embedding models out of chat model selection
(chat selector, default and recent selection, title generation, workflow model
pickers); the model library and details still list them with their purpose.
Saved selections that point at such a model are not rewritten and resolve through
the existing "model not in the list" path. It does not imply any embeddings
generation API.
