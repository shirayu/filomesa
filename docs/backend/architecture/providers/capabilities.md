# Backend / Architecture / Providers / Optional Capabilities

See [Providers](../providers.md) for the core adapter contract this page extends.

Not every provider supports every management or telemetry surface. Capabilities
that are only meaningful for a subset of providers (dynamic model management,
runtime performance stats) are expressed as separate `Protocol`s in
`domain/services/llm_provider.py`, not as required methods on
`LLMProviderInterface`. Callers check support through the paired
`supports_*()` helper rather than provider-type string comparisons, keeping
`LLMProviderInterface` itself provider-neutral.

| concern | contract |
| --- | --- |
| Optional capability shape | Each optional capability (for example dynamic model management and runtime performance stats) is a separate `Protocol` in `domain/services/llm_provider.py`, not a required `LLMProviderInterface` method. That module owns the complete set; this page does not enumerate it. |
| Capability detection | Callers use paired `supports_*()` helpers instead of provider-type string comparisons. |
| Model-management identifier | Use cases resolve `WireModelId` through `ModelIdentifier`, then pass only `ProviderModelId` to provider adapters. |
| Catalog identifiers | `wire_model_id` is the user-action and persistence reference; `provider_local_id` is provider-owned display/detail data. |
| Runtime status audience | Authenticated users may see telemetry because it is a chat-time resource signal, not only administrator configuration. |

The running-model status stream is available when at least one active provider
supports model management. If no active provider has that capability, the API
returns an empty HTTP 204 before starting SSE. A supported provider with no
ready models still uses the 200 SSE contract; an upstream failure does not
change the capability decision.

Each running-model frame carries `running_models` plus an additive
`catalog_refresh_required` obligation. The obligation means "refetch the model
list", not "the catalog changed". It is set for the first valid snapshot of every
upstream connection (including reconnects) and for changes of the observable
catalog identity described in [llama-swap](./llama-swap.md). The stream use case
invalidates the affected provider in the shared model-list cache before it
publishes the obligation, ORs obligations across updates and providers since the
previous frame, and clears them only when a frame is yielded. Transport failure
clears ready IDs but neither changes identity nor creates or erases an
obligation. The use case receives the same cache instance as model discovery
through DI; it never imports the infrastructure cache.

Each frame also carries an additive `loading_models` array (always present, empty
when nothing is starting) of models whose upstream state is `starting`, each with
nullable `progress_fraction` (finite 0..1) and `message` (truncated to a Pydantic-owned
maximum length). `running_models` stays ready-only, so legacy consumers are unaffected;
ready and loading IDs are disjoint and loading IDs are unique. The use case retains the
latest accepted loading state per provider independently of ready IDs: transport failure
clears ready IDs but retains loading, an accepted snapshot replaces it, and a provider
stream that ends clears that provider's loading (publishing a frame when it was
non-empty). Runtime-only updates add no refresh obligation and never erase a pending one.

Each loading entry also carries an optional `loading_elapsed_ms` (non-negative integer;
absent from frames of older backends): the monotonic time between the moment that SSE
subscription first observed the model starting and the frame being built. It is a backend
observation, not the upstream load duration, because llama-swap reports no start time and a
model already starting at subscribe time is measured from subscribe. The origin is kept per
subscription, per `(provider, model)`; it survives progress or message updates and transport
failures, and is discarded when the model leaves the provider's loading list or the provider
stream ends, so a later start measures from zero. Nothing is persisted or shared across
subscriptions, and no wall-clock time is sent.

Each frame also carries `paused_models` (always present): provider-local models whose
llama-swap upstream is paused. The app only observes the pause; it never sends
pause or resume requests, stores the state, or applies its own timeout. `ModelManager`
confirms the value from `pauseChanged` events of its `/api/events` connection and
publishes it with every snapshot, so the value is replaced, never merged. A
connection starts not paused (upstreams without the feature never send the event), a
transport failure or EOF returns to unknown and publishes nothing paused, and the next
connection re-confirms it. Malformed `pauseChanged` events are ignored and keep the
confirmed value. Peer models (`peerID` not empty) are never reported as paused. The
use case replaces the provider's paused models on every accepted snapshot and clears
them when the provider stream ends.

The authenticated `/api/models` path uses a process-local provider model-list
cache as a latency optimization. It caches only raw provider model lists for a
short TTL, joins concurrent requests for the same provider into one
single-flight, and applies a shorter failure cooldown after an expired refresh
fails. A failed refresh does not serve an expired success. Provider create,
update, delete, and active-state changes invalidate that provider generation;
the cache is not shared across workers or replicas. Model qualification checks
the generation again after resolving provider metadata and capabilities, so a
provider mutation retries the whole provider snapshot instead of combining raw
models and metadata from different generations.

`ModelManager` (`infrastructure/providers/model_manager.py`) owns both the
llama-swap-style model-management endpoints (`/api/events`, `/upstream/*`,
`/api/models/unload/*`) and the performance-telemetry endpoint
(`/api/performance`). Performance stats are auxiliary telemetry: a missing
capability, a disabled upstream feature, and a transient fetch failure are all
normalized to `None` rather than raised, so they never fail provider CRUD or
chat flows. `CancelledError` still propagates.

Model-management calls take provider-local opaque IDs, not public wire model
references. Use cases resolve `WireModelId` through `ModelIdentifier`, then pass
only `ProviderModelId` to provider adapters. Catalog responses may expose both
`wire_model_id` and `provider_local_id`; the former is the user-action and
persistence reference, while the latter is provider-owned display/detail data.

`domain/value_objects/provider_performance.py`'s `ProviderPerformanceStats` is
a provider-neutral current-sample contract, not a mirror of any upstream
telemetry payload. It exposes resource facts in application units and names:
byte-size values are raw bytes using `ByteSize`, utilization and temperature
values carry explicit unit names, and upstream-only fields that are not shown to
users are not part of the contract.

Performance unit values such as percent, Celsius, watts, and load average do
not get frontend semantic brands while they remain current-sample display
telemetry. Field names and backend `Annotated`/Pydantic constraints own the unit
contract. Reconsider dedicated semantic types only if these values become
persisted history, chart state that the frontend transforms over time, or
request inputs such as alert thresholds.

`ProviderPerformanceStats.sampled_at` is the provider telemetry sample time.
The status response's `checked_at` is when this application resolved the status
request. UI resource displays should prefer `sampled_at` for "sampled" or
"collected" time and reserve `checked_at` for request diagnostics.

`ProviderPerformanceStats.gpus` is still a current-sample contract: at most one
entry per `gpu_id`, never a time series. `gpu_id` is the upstream device
identifier (for llama-swap, a PCI address such as `pci:0000:01:00.0`), not a
positional index: different vendors' GPUs can both report index 0. This is
enforced by a `model_validator`, not just convention. Upstream sources such as
llama-swap's `/api/performance` return buffered per-metric histories; adapters
own reducing them to the newest sample per metric before constructing this
model, and must not report a metric whose newest sample is stale (llama-swap
pauses GPU monitors while no model is loaded, but keeps their history). A payload
the adapter cannot interpret is a failed fetch (no telemetry), never an empty
successful one.

A single out-of-range reading never discards unrelated telemetry. The domain
types own what is in range; the adapter validates each metric against them, drops
only the offending metric (or the whole GPU when its required VRAM figures are
bad, or the host stat when a required host metric is bad), and logs the metric
and device without the value. Per-core CPU figures are all-or-nothing: if any core is missing or out of range
the list is empty, because dropping one core would renumber the rest. Values are
never clamped or corrected. A repeated
device id keeps the first device. When no GPU and no host stat is current, the
result is no telemetry (`performance=null`) rather than an empty sample stamped
with the current time, so the UI shows "unavailable" instead of a fresh-looking
blank.

`ProviderPerformanceStats.gpu_monitoring_waiting_for_model` reports that
llama-swap's GPU monitors are paused until a model is loaded (its default, so
idle GPUs can power down), which is why `gpus` can be empty while `system` is
present. It is a boolean derived from the upstream `waitingForModel` list; the
upstream monitor names are not part of this contract. It means "at least one
monitor is paused", so it can be true while some GPUs are still reported;
consumers use it to explain an empty `gpus`, not to hide present data. It says nothing about host
telemetry, which is never paused. It is not set when no telemetry is returned at
all (`performance=null`).

The provider runtime status API exposes this telemetry to authenticated users,
not only administrators, because it is a chat-time resource signal rather than
provider configuration. `is_active` remains a stored configuration flag and does
not gate runtime status resolution; inactive providers may still report
supported telemetry or an unavailable runtime snapshot.
