# Backend / Architecture / Providers / Model Catalog

This page defines how provider metadata becomes the model catalog contract.
See [Providers](../providers.md) for adapter ownership and request behavior.

## Model Attribute Resolution

Model family and size are explicit provider metadata, not attributes inferred
from an opaque model identifier or display name. The llama-swap adapter boundary
accepts only `meta.llamaswap.model_family` (a non-blank string) and the
byte-valued `meta.llamaswap.estimated_vram_bytes` and `meta.llamaswap.file_size_bytes`
(each a finite positive number), normalizing them to same-named provider-neutral
fields. Missing or malformed values become unknown, and unrelated llama-swap
metadata is ignored. `name` remains display-only; `model.id` remains the
provider-call identifier and wire model reference everywhere else.

Model responses and catalog provider appearances also carry the generated
`provider_type` contract. A catalog item does not flatten this value because a
canonical model may have appearances from multiple provider implementations.

## Directional Model Capabilities

`ModelCapabilities` is a provider-neutral public contract with four independent
directions: `image_input`, `image_output`, `audio_input`, and `audio_output`.
The llama-swap `architecture.input_modalities` and
`architecture.output_modalities` lists are one provider-direct source for all
four directions. When that metadata is valid, a missing or empty list means
`unsupported`; provider-derived audio helper flags are not a second source.

Image and audio source selection happens once per provider appearance. Valid
architecture metadata owns those directions; otherwise LiteLLM is the whole-source
fallback (`supports_vision` maps to `image_input`, and audio flags map to matching
directions). Invalid optional fields do not invalidate valid architecture.

Provider-reported reasoning support takes precedence over the LiteLLM reasoning
fallback independently, because llama-swap reports it in model-list metadata even
when its architecture block is absent. If provider reasoning is undeclared,
`supports_reasoning` is used only when architecture metadata is invalid. Model
list and catalog responses share the same resolved result, and catalog summaries
use the first appearance after wire-model-ID sorting.

Direct llama.cpp obtains its template effort declaration from the server-level
`/props` response and projects it into the same provider-neutral model-list
reasoning shape. The props request is optional and bounded; unavailable or
malformed props leave the model list usable and retain any model-list declaration.
Values the template rejects are excluded from the published effort list.
Chat admission rejects images only for explicit
`image_input`/`unsupported`; generated API types and runtime schemas own the
frontend vocabulary, while `unknown` remains optimistic.

Reasoning effort selection is a request-time setting; the model's optional
`reasoning_efforts` list is descriptive capability metadata. The chat use case
owns typed `ChatParams.reasoning_effort`, applies the reasoning-support gate,
and emits top-level `reasoning_effort`; provider options cannot override it,
and unset values are omitted so defaults apply.

A non-empty upstream effort list also publishes `none` unless the provider declares
reasoning `mandatory`, because such lists can name only thinking levels (llama.cpp
omits `none` yet accepts it). A provider that rejects `none` without declaring
`mandatory` surfaces that rejection at request time.

## Composer Generation Parameter Vocabulary

`ChatParameterKey` (`temperature`, `top_p`, `frequency_penalty`, `presence_penalty`,
`max_completion_tokens`, `seed`) is the closed, Python-owned vocabulary of generation
parameters exposed to the composer. The provider API does not publish per-model support
metadata for these parameters, and adapters do not promise that every upstream model accepts
every value. The frontend passes selected values through the common generation request path;
provider-specific behavior remains owned by the upstream implementation.

`meta.llamaswap.recommended_<parameter>` (one flat scalar key per `ChatParameterKey`, e.g.
`recommended_temperature`) is a repository-owned llama-swap config extension, not part of
the upstream schema, and is opt-in per model. Each key is validated independently against
the same type and range as the matching `ChatParams` field (`bool` never coerces to
`int`/`float`; `NaN`/`Infinity` are rejected); an invalid value drops only that field, never
the whole model or the model list. `ModelResponse.recommended_chat_params` and catalog
`ProviderAppearance.recommended_chat_params` expose the result, or `null` when no field
validates. Both the model list and catalog appearance draw from the same normalization
function, so their exposed vocabulary and recommendations cannot diverge.

## Context Window Resolution

`model_metadata.py`'s `resolve_context_window_tokens` owns the real context
window shown to users, separately from the LiteLLM-sourced input limit
described in [LiteLLM Input-Limit Catalog](#litellm-input-limit-catalog). Precedence is: an exact wire-model-ID
match in `ModelSelectorSettings.context_window_overrides`, then a positive
integer provider-reported `context_length` extension (llama-swap's
`/v1/models[].context_length`), then unknown. Untrusted upstream values are
validated before use: `bool` is rejected explicitly (Python treats it as an
`int` subclass), and zero, negative, or non-integer values normalize to
unknown rather than failing model list retrieval. The raw `context_length`
extension is an internal resolver input and is stripped before it reaches the
public model-list and catalog contracts; only the resolved
`context_window_tokens` / `context_window_source` fields are public. A
separate `input_limit_tokens` / `input_limit_source` pair on those contracts
exists for a different concept (an input-size ceiling, not the real context
window) and must not be merged into this resolver's precedence.

## LiteLLM Input-Limit Catalog

`LiteLLMContextCatalogClient` is an auxiliary provider-data owner. It fetches
the configured LiteLLM catalog only when model discovery needs it, accepts only
positive integer `max_input_tokens` values from chat-mode entries, and matches
bare top-level model keys exactly. Provider-prefixed keys and providers that do
not advertise the catalog capability are rejected before lookup. The client
uses the configured TTL with single-flight refresh; its default is owned by
`filomesa/domain/constants.py` and consumed by the catalog setting in
`filomesa/domain/value_objects/system_config.py`.
The Admin settings contract can change the TTL, and the active catalog client
uses the updated value. Timeouts, transport errors, malformed JSON, and schema
failures normalize to an unknown input limit and never fail model discovery.

Successful parsed catalogs are persisted in the dedicated
`litellm_catalog_cache` singleton row. Startup restores the row only while its
original fetch time remains inside the configured TTL; an expired or failed
refresh does not reuse stale values. The region-scoped admin settings contract owns the
HTTPS fetch URL, while the admin refresh endpoint bypasses the TTL and commits
the new parsed catalog before reporting success. The cache table and its
repository are owned by this catalog adapter, not by `SystemConfig` or the
provider configuration repository.
