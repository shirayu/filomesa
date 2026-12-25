# Content

This document owns chat message content shape, visible text derivation,
generation metadata, and model/provider display boundaries.

## Search Text Vs Display Text

Message `text_content` is search-index text derived by the backend and may
include text-attachment content. Message body rendering, copy actions, and
workflow/request payload construction that needs visible text should derive
display text from `parts` instead of treating `text_content` as user-visible
body text.

## Generation Metadata

Generation metadata belongs to the exact content parts it describes. Editing,
resending, or continuing a message should build a new message shape through the
chat builders and avoid copying stale `generation_request`,
`generation_result`, or `generation_telemetry` from a different content shape.
Backend validation should keep rejecting telemetry references to unknown part
IDs; frontend save boundaries should normalize or drop invalid telemetry rather
than weakening the domain invariant.

## Finish Notices

A finished assistant message that did not complete normally shows a subdued
notice row under its body: a recorded failure, a `length` cut-off, a
`content_filter` stop, or an empty response (no visible text or reasoning, and
not `aborted`). A recorded failure takes precedence. The notice is
derived only from the message's persisted data by one pure function, so a
message that just finished streaming and the same message reloaded from storage
resolve identically; it adds no state. The function compares finish reasons
through the generated `FINISH_REASON` constants only. The `length` notice
offers the existing continue command and is disabled whenever generation starters
are. The failure notice offers the existing regenerate command as a retry, plus
continue when the answer has text; no new action exists. The metadata details
table stays the full record, including the failure's source, error code, stream
position, and error ID when they were recorded.

A subdued badge marks a failed answer and an interrupted (`aborted`) one, from
the same persisted record. An interruption is the user's own action, so it gets
the badge without a notice or extra actions. Token usage of either never feeds
the context usage indicator. [Generation Failure](../../../backend/architecture/providers/stream-wire-contract.md#generation-failure)
owns the failure record and the meaning of its source.

## Session Information

The chat header opens a panel about the whole session, available once the
session is persisted. It reports the failed answers on every branch, because a
retried failure leaves the visible branch, and details the newest one with the
same rows as the message details table. The panel derives the failure rows from
the loaded messages; its content mounts only while open.

The panel also shows the server's
[generation statistics](../../../backend/architecture/usecases.md#session-generation-statistics),
which cover every branch and only the messages that still exist. The frontend
never recomputes them. Because the query lives in the panel content, a closed
panel sends no request. An open panel reads them again when the session's
canonical revision, settlement generation, or set of finished answers changes.

## Structured Output Display

An assistant message whose persisted generation record (`generation_request.chat_params.response_format`)
is `json_object` or `json_schema` is shown as formatted JSON once it has finished and its whole text
parses as JSON. The decision comes from one pure function over persisted data only, so a message that
just finished streaming and the same message reloaded resolve identically; message appearance is never
used to guess that output is JSON. A recorded failure, a `length`, `aborted`, or `content_filter` finish, or text that is empty or does
not parse, keeps the raw text and adds a subdued "could not be read as complete JSON" notice; nothing is
repaired or completed.

The raw text is canonical. The formatted text is display-only: it is rendered through the existing code
block as a fenced `json` block whose fence outgrows any backtick run in the content, so string values are
never interpreted as Markdown or HTML. A formatted body offers JSON and Raw tabs (per message, local
state); the Raw tab shows the text verbatim, and a `json_schema` generation adds a Schema tab with the
schema from its generation record. Message copy, editing, and search keep using the raw text; an
active search shows the raw text. The code block's own copy action copies the formatted view. Bodies above
a fixed size limit are shown raw.

Only "parses as JSON" is shown. Schema conformance is not validated or implied.

### Streaming Projection

While a structured generation streams, the body shows a provisional structure labelled as such, under the
same tabs. It comes from a shared incremental parser (`features/chat/structuredOutput`) that
has no React or workflow dependency and receives each stream delta once. The parser keeps three concepts
apart: a provisional snapshot (open containers closed, open strings kept, unfinished numbers, literals,
and keys omitted), closed values (syntactically closed, delivered once with their path; a number closes
only at a following delimiter, or at EOF when it is the whole document), and document completion.
Invalid input is terminal; EOF or Stop is reported separately from completion. None of this implies schema
conformance, and none of it is stored.

When streaming ends, the finished-message function above takes over: a stopped, cut-off, or unfinished
body shows its raw text with the notice rather than keeping the provisional structure. Non-JSON streaming
text and bodies above the size limit stay raw. The workflow trigger integration is a separate consumer of
the same parser API.

The generation popover edits the JSON Schema in the shared JSON editor, which highlights while typing and
reformats only on request; the message details show the recorded `response_format`, including the schema,
from the generation record.

## Message Identity Across Boundaries

The canonical response and streaming persisted-message payloads require a
non-null `MessageId`; ChatTree `Message` nodes also require a non-null, unique
ID. Save requests, domain messages before persistence, and portable import
documents may carry a nullable ID because they represent pre-save data. The
temporary import adapter materializes missing IDs before loading ChatTree, while
the save adapter preserves nullable IDs for backend allocation.

An import command captures its temporary or saved destination when the user starts
the import, independent of whether the source is JSON, TOML, or ZIP. Temporary
imports replace the current temporary chat's messages and title without creating
a saved session or navigating. Temporary ZIP imports use the generated
session-free response, preserving its message IDs, relationships, and media
metadata in ChatTree.

Portable import documents also tolerate missing `session.created_at`,
`session.last_activity`, `messages[].created_at`, and
`workflow_execution_history`. Exported documents require these fields, while
imports supply neutral values for missing timestamps and history instead of
rejecting the file. These defaults belong to the import boundary and do not
change the saved-message contract.

An absent `parent_chat_message_id` in an import means no parent was recorded;
the import uses the previous message in file order as a best-effort parent.
Explicit `null` remains a root. This fallback does not reconstruct branch
structure, and dangling parent references are rejected by the backend before
the import is saved.

## Model Info

Model detail popovers always render the model and provider fact rows. Unknown
values are represented by `?`; a field that is not separately provided or is
not applicable is represented by `—`. When the model response carries a generated
`provider_id` contract, the provider resource row renders runtime status,
including unsupported, loading, and unavailable states. Provider info may show
a compact resource summary with an explicit link to `/providers/{provider_id}`
for the richer runtime resource snapshot. Model select rows do not poll
provider status. Unknown family and size values for a `llama_swap` provider are
actionable: their `?` value opens a setup popover containing the provider type,
the expected `metadata` keys, and the llama-swap configuration documentation.

## Active Branch Context Usage

The composer's context-usage indicator is a snapshot, not a live estimate: it
reflects the provider-reported `token_usage` of the last completed assistant
generation on the active branch, evaluated only when that generation's
`generation_request.model` matches the currently selected model. A streaming,
aborted, or model-mismatched last assistant message never falls back to an
earlier generation; the indicator surfaces an explicit unavailable state
instead of resurrecting a stale snapshot. This selector reads
`chat.data.messages` (the active branch), never `chat.data.allMessages` (the
export-scoped conversation dataset used by history export and sibling/branch
tooling), since the two datasets answer different questions and mixing them
would blend sibling-branch or session-wide usage into a per-branch snapshot.

The assistant message `generation_request` snapshot also retains the typed
`provider_request_options` used by that generation. Session readback and
portable export/import preserve the full value, including arbitrary declared
keys and list contents; it is separate from workflow execution history.

The same snapshot may carry `context_selection`, ordered saved session message
IDs, and an optional `selected_message_count`. The effective
`chat_prompt_config.history_message_count` is the source of truth for the
history setting; the selection block records the result only.
The count records selected active-branch history messages that remain in the
effective provider request, including temporary history, while excluding the
current input and synthetic workflow messages. Saved IDs describe only saved
history and do not preserve message bodies or promise reconstruction after
deletion. A zero setting requires zero selected history and no saved IDs. A
positive setting bounds the selected count and saved IDs; an omitted or null
setting means all history and has no upper bound. Older snapshots may omit the
selection block or count. Assistant message bodies show a subdued context badge
only when a bounded setting selected history, or when the setting was current
message only. Message Details presents the configured setting and selected
count on separate rows, so an upper bound is not mistaken for the number
actually used. The count describes the app-selected message range and does not
claim provider token-level retention.

Context-window and input-limit metadata come from the generated model-list and
catalog contracts (`filomesa/presentation/schemas/responses/model_catalog.py` and
`filomesa/domain/value_objects/model_catalog.py`): a known context window
renders a window-relative percentage of `total_tokens`; a window that is
unknown but has a LiteLLM-catalog input limit renders a separate
input-limit-relative percentage of `prompt_tokens` instead, never conflating
the two. Model detail popovers display both values and their source when
available. `useChatComposerProps` owns deriving this presentation state and
recomputes it on branch switch, model switch, and stream finalization (using
`generationFinalizedVersion` as an explicit trigger, since the active-branch
message array can mutate in place during streaming). `ContextUsageIndicator`
owns only rendering the already-derived state and does not re-resolve model
or generation identity.
