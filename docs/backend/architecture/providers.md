# Backend / Architecture / Providers

Provider adapters isolate external LLM APIs from the application contract. The rest of the
system should see provider-neutral request, streaming, model, error, and cleanup behavior.

Provider configuration owns the provider implementation type and the Active state.
The runtime provider registry keeps that type as a startup/configuration-update
projection alongside the live adapter so model discovery can attach it to each
model response and provider appearance. It is not an independent configuration
source and it does not own a Provider Default.

`ProviderType` is the declaration of the upstream wire dialect. `llama_cpp` adds
direct llama.cpp servers without llama-swap management or LiteLLM catalog features.

## Provider And Model Selection

Provider choice and model choice are separate contracts. A provider is
available when its persisted configuration is valid and Active; application
startup and read-only diagnosis do not require an Active provider, and do not
require a default provider or a saved user model. The registry resolves an
explicit model reference through its provider and never substitutes another
provider when the reference is unavailable.

The canonical model reference is the qualified wire value
`provider_id/provider_model_id`. The user `default_model` setting stores that
qualified value or `null` for an explicit re-selection state. A bare model
reference is qualified only when exactly one provider is Active: the registry
assigns it to that provider and then checks that the provider has the model.
Zero Active providers return
`NO_ACTIVE_PROVIDER`; multiple Active providers make a bare reference fail with
`AMBIGUOUS_MODEL_REFERENCE`; an unknown model fails with `MODEL_NOT_FOUND`; and
an inactive provider fails with `PROVIDER_INACTIVE`. These failures are
fail-closed and never fall back to a different model or provider.

Deactivating or deleting a provider clears matching persisted `default_model`
values to `null` without selecting a replacement. A `null` setting is not a
startup failure, but a model-selection operation must return
`MODEL_SELECTION_REQUIRED` until the user chooses a model. Any future
provider-to-provider fallback or priority policy is a separate runtime
contract, not a reintroduction of Provider Default.

The Python API schemas and error contracts are the source of truth for this
boundary. OpenAPI and the frontend API artifacts are regenerated from those
schemas; frontend settings and chat consumers import the generated contract and
must not recreate provider or model vocabularies locally.

### Model List Availability

`ListModelsUseCase` owns the meaning of `/api/models`, not just its `models`
array. It computes a required `ModelAvailability` (`filomesa/domain/value_objects/model_availability.py`)
from the provider registry observation for that request: `no-active-provider`
when zero providers are registered, `partial-failure` when one or more
providers failed to list models (independent of whether other providers still
returned some), `no-models` when every active provider succeeded but the
combined catalog is empty, and `available` otherwise. `partial_errors` remains
the per-provider diagnostic detail and is not a substitute for this enum.

The wire `ListModelsResponse.availability` field is required: the server
always sets it, and a response without it does not satisfy the response schema
or the generated frontend type. Callers must not infer "no active
provider" from an empty `models` array on their own -- an empty catalog, a
provider outage, and an unconfigured deployment are distinct states that this
enum exists to keep distinguishable. HTTP/auth failures on the endpoint itself
are surfaced as errors, not as a fabricated availability value.

Model existence checks use the same `ProviderModelListCache` as model listing,
so a catalog invalidation refreshes both the displayed choices and registry
validation. The registry owns the existence decision; the cache owns the
provider catalog snapshot and its refresh behavior.

## Adapter Responsibilities

Adapters translate:

| application side | adapter responsibility |
| --- | --- |
| Domain/provider configuration | Translate into SDK-specific options. |
| Provider-neutral messages and content parts | Translate into upstream request payloads. |
| Upstream streaming chunks | Translate into the domain streaming contract. |
| Upstream errors | Translate into `AppException` with stable error codes. |
| Provider model metadata | Translate into application model records. |

The OpenAI-compatible adapter owns the small, explicitly reviewed table of
upstream image-input rejection payloads. It may map a matching `400`
BadRequest only when the provider-bound chat payload contains an image part to
`ValidationErrorCode.FIELD_INVALID`. The mapped message is provider-neutral
and has no provider code, raw message, or diagnostic context. Model discovery,
text-only requests, non-chat operations, and unmatched BadRequest payloads keep
their existing error mapping.

llama.cpp chat-template rejection maps to `ValidationErrorCode.FIELD_INVALID`
only for a 400 `invalid_request_error` matching the non-empty requested value
and listing 1-16 supported levels, each 1-32 characters without whitespace or
controls. The safe message includes validated values without upstream context.
Malformed payloads keep their existing mapping in non-streaming and pre-stream
rejection paths.

Provider-bound messages are a separate domain type (`ProviderMessage`) from persisted
`ChatMessage` parts. Persisted `ImagePart` / `InputAudioPart` stay asset references and
never carry bytes; use cases convert them in one place (`provider_message_conversion`)
into `ProviderImagePart` / `ProviderAudioPart`, which hold the resolved bytes and
content type for a single request. The send, continuation, workflow-patch, and
sessionless completion paths all pass through that conversion, a missing or foreign
asset fails conversion with `FIELD_INVALID` before the provider is called, and adapters
never read media storage.

The adapter translates `ProviderAudioPart` values into an OpenAI-compatible
`input_audio` block with raw base64 data and a provider format from the backend MIME
map; only WAV and MPEG/MP3 are sendable, using the original audio variant, and
unsupported formats are rejected before the provider request. The provider payload
builder owns an explicit disposition for every part on a request-bound message: sent
(`TextPart`, `TextAttachmentPart`, `ProviderImagePart`, `ProviderAudioPart`), excluded
by policy (`ReasoningPart`, never replayed as request content), or rejected (any other
type). A message left with no sendable content after exclusion is rejected with
`FIELD_INVALID` rather than sent empty or text-only. The sessionless and
persisted/continuation streaming paths share this builder so the disposition cannot
diverge between them.

A failed or aborted answer that holds no text beyond whitespace is kept in the conversation but never
becomes provider context: it has nothing to send, so the rule above would otherwise reject every later
request on that branch. Reasoning does not count as text here. `interrupted_without_output`
(`domain/entities/chat_message.py`) owns the decision; [Generation Failure](providers/stream-wire-contract.md#generation-failure)
owns the failure record it reads. The exclusion runs before history selection, so such an answer neither
uses a history slot nor completes a user/assistant pair, and context provenance does not list it. An
interrupted answer with text is sent like any other answer. The user messages around an excluded answer
stay as they are and may be adjacent. The frontend applies the same rule to requests it assembles itself,
and the CLI uses the domain rule; `chatPromptConfig.cases.json` is the shared expectation for both sides.

The sessionless `ChatCompletionRequest` wire boundary closes `content` to the known
`text`/`image_url`/`input_audio` part shapes via a discriminated union. An unknown or
malformed content part fails request validation instead of being silently dropped from
the message sent upstream, and a message left with no non-empty text, image, or audio
part after parsing is rejected the same way. This wire schema is upstream of, and
independent from, the persisted `ContentPart` disposition table above.

Provider SDK types and quirks must not leak into domain or use-case code.
Provider ports use SDK-independent model metadata and completion result values.
The OpenAI-compatible adapter translates SDK responses into those values and
translates typed application parameters into upstream request payloads. The
composition root captures shared HTTP clients in provider factories, so
provider construction does not pass transport clients through use cases.

Internal chat streams carry the closed, SDK-independent event contract owned by
the domain. Provider adapters map upstream chunks and failures into those events;
use cases capture typed content and metadata without decoding SSE. Presentation
serializes the completed event stream to the existing SSE wire format. This keeps
the external stream contract stable while preventing wire framing from becoming
an application input format.

## Request Options

Provider options are an adapter boundary. Use cases decide the application
intent; adapters decide how that intent maps to a specific upstream provider.
Workflow-declared chat-template options use a closed value shape: scalar JSON
values, lists of scalars, or lists of flat scalar objects. Empty values are
omitted recursively. The application validates this shape and key names, while
the upstream chat template owns the meaning and accepted values of each key.
No model-specific option vocabulary or normalization belongs in domain or
frontend code.

Workflow provider options are request-scoped and are not part of persisted chat
parameters or message history. When a session generation runs, the final typed
options sent upstream (after workflow patches) are recorded on that assistant
message's `generation_request` snapshot and included in session responses and
portable chat exports. Missing options are omitted; older snapshots without the
field remain valid. The value records request intent and is not a workflow
execution-history record. The OpenAI-compatible adapter forwards the typed
application contract through its SDK extension mechanism; the SDK wrapper is
removed when it builds the upstream JSON body.

## Streaming Contract

Provider interfaces carry SDK independent typed chat events internally. The use case
consumes those events directly, and the API presentation boundary serializes them to the
existing SSE wire format. See [Provider Streaming
Contract](providers/streaming-contract.md) for the internal event and adapter behavior.

The OpenAI-compatible adapter separates leading `<think>` / `<thought>` blocks into `reasoning_content`; [Provider Streaming Contract](providers/streaming-contract.md) owns the normalization rules.

Provider SDK retries are explicit at client construction. The current policy
allows two retries (three total attempts), matching the locked OpenAI SDK
3.72.0 default inspected on 2026-12-24. This value is application-owned so a
future SDK default change cannot silently change provider request counts.

For OpenAI-compatible chat completions, refusal text is copied to `content` when the answer content is
empty, for both streamed deltas and non-streaming messages. The upstream `refusal` field remains
present on the response. If both fields contain text, `content` remains the displayed answer and the
adapter logs that both were supplied. Persisted messages therefore use the existing text contract;
distinguishing refusals with a dedicated stored content type is outside this contract.

## Cleanup

OpenAI wrappers borrow a composition root-owned lifespan client, separate from model-management traffic; cleanup closes it after startup failure or shutdown.
Temporary provider resources need explicit cleanup; supervised cleanup isolates errors and waits for in-flight work.

Infrastructure tasks created outside the supervisor use the shared async-task
observer. It retrieves terminal exceptions after a cancelled waiter or a
fire-and-forget owner exits; raw `asyncio.ensure_future()` is
blocked by `lint:architecture:async-task-ownership`.

## Adding A Provider

Add a provider by implementing the provider-neutral adapter contract, mapping
errors and streaming semantics, and adding contract tests for request
translation, stalled streams, malformed responses, cleanup, and model discovery.
Do not add provider-specific conditionals to use cases unless the domain
contract itself changes.

## Model Catalog Contract

Provider metadata normalization, directional capabilities, generation
recommendations, context-window resolution, and LiteLLM input-limit lookup
form one model-catalog boundary. See [Model Catalog](providers/model-catalog.md)
for source precedence and public-field ownership.

## Optional Capabilities And Upstream Schema Snapshots

Optional per-provider capabilities (dynamic model management, runtime
performance telemetry), frozen upstream schema snapshots, and
[llama-swap version eligibility](providers/llama-swap.md) have their own pages:

- [Optional Capabilities](providers/capabilities.md)
- [Upstream Schema Snapshots](providers/upstream-schema-snapshots.md)
