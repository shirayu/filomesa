# Title Generation Settings

Title generation preferences use the existing chat setting region for storage
and updates. The User Settings dashboard presents them on a dedicated page so
title generation does not share its editing surface with chat display options.

The optional dedicated model setting affects automatic session titles and
manual title candidates. When disabled, generation follows the current chat
model selection. When enabled, the saved model ID is required and applies to
saved sessions, temporary sessions, and candidate regeneration. Chat model
selection and the chat default model remain unchanged.

When the selected title model supports model management, the title request
starts it on demand and acquires a runtime lease for the duration of generation.
Concurrent operations in the same tab share the lease. Generation releases its
temporary protection after the last operation finishes unless the user has an
explicit keep-alive lock. Explicitly unlocking during generation releases the
current tab's lease and lets the provider operation fail if the model is then
unloaded; cleanup for that operation does not reacquire protection. For a
provider without model management, title generation skips app-controlled startup
and leasing and sends the inference request directly; provider inference errors
still fail generation without switching to the chat model. Media is included in a title request only
when `title_generation_media_enabled` in the [chat settings](settings.md) is
enabled and the selected title model supports the relevant media capability.
Unknown or unsupported model capabilities exclude media, even when the setting
is enabled.

Title requests start with reasoning effort `none`, because a title is a short
summary that should not wait on model thinking. The chat-level reasoning effort
default and per-conversation override are not inherited, so a high chat effort
does not slow titles. A before-stream-start workflow can explicitly override the
title request's reasoning effort through its chat-parameter patch. The existing
reasoning capability gate still applies: the parameter is sent only when the
title model's reasoning capability is `supported` and any declared effort list
includes it. llama.cpp accepts `none` on any model, so title-only capabilities
include `none` for direct llama.cpp. llama-swap keeps its existing title policy:
anything other than an explicit `unsupported` counts as `supported`, and the
title-only effort list includes `none`. These projections do not change the
chat composer's selected-model capabilities or effort choices.

For automatic title generation, a selected workflow containing
`step.set.title_override` is resolved before title-model availability and lease
checks. A fixed result uses the normal title persistence path without a model
completion. When no override is produced, the same workflow resolution is
reused by normal model generation.

The saved title generation context limit defaults to 3,000 Unicode code points
and accepts 1,000 through 12,000. It budgets message text and text attachment
bodies after title-specific message filtering; it does not estimate tokens or
guarantee that a provider context window will fit. Custom prompts and image or
audio payloads remain outside this character budget. When history exceeds the
limit, title generation keeps the first and recent user context first, then
uses remaining space for recent assistant messages, with omission markers
included in the budget. This only changes title request input; chat requests and
stored conversation history keep their original content.

Decision conversations are titled deterministically and ignore these settings. The
title is the trimmed state of the first stored Decision input, else its first
question text, with the same normalization and maximum length as generated titles.
Saved sessions use the existing title update mutation with the session id of the
trigger, temporary sessions use page state, and existing or manual titles are
kept. No title model is validated, started, or leased, and no inference runs.
Explicit title generation is unchanged, but Decision messages are not provider
context, so it sees only ordinary chat content.

## Progress and Stop

Automatic title generation (saved and temporary sessions) shows progress next to
the title and offers Stop there; manual title candidates offer Stop on the
generate control and in the candidate popover. Each run is owned by its caller:
the caller creates an `AbortController`, passes its signal through the mutation
variables and `titleGenerationService` to the HTTP request, and exposes progress
from its own state so it disappears the moment Stop is pressed.

Stop is a client-side abort and is not a failure. It sends no error notification,
applies no title or candidate list, and releases any model operation lease the run
acquired. Suppression applies only to an abort of the run's own controller; every
other error, including network failures, is reported as before. After Stop the run
is not retried: a stopped saved run keeps its once-per-session guard and drops its
pending intent, a stopped temporary run is marked generated, and both are re-armed
only by the existing session switch and temporary-mode lifecycle. Manual candidate
generation is unaffected by a stopped automatic run.

Stop does not guarantee that the backend or provider stops generating (the request
is a non-streaming POST), and it does not cancel a model start already in progress:
the start may complete, the title request is not sent, and the lease is released.
