# Backend / Architecture / Entities

Domain entities and value objects carry business meaning. They are not passive
data mirrors of database tables or API payloads.

## Entity Responsibilities

Entities own invariants that must hold regardless of transport or persistence.
They should expose behavior in domain language and avoid infrastructure
concerns. Persistence identity, timestamps, and serialization details are allowed
only when they are part of the domain contract.

Important aggregate areas:

- users, API keys, and authentication state;
- chat sessions, messages, content parts, media references, and generation
  records;
- provider configuration and model identity/annotation concepts;
- workflow definitions and user-owned workflow state;
- system configuration represented as validated domain policy.

## User Identity And Authentication State

The domain `User` represents the application's stable principal and owns
authorization and account-admission meaning: its `UserId`, role, active state,
expiry, and profile attributes. User-owned aggregates refer to that identity;
an email address is not an external identity key and must not replace the
`UserId` used for ownership.

Authentication secrets are not part of the `User` entity. Local password
credentials are a separate persistence concern, and a password hash must not
be copied into the domain user or public response model. A future federated
identity is identified by its `(issuer, subject)` pair and resolves to a
`UserId`; federation protocol verification and account linking remain outside
the current domain contract.

## Chat Message Identity

Domain messages and save/import inputs may have a nullable ID until persistence
assigns one. Response and persisted-stream payloads are post-persistence
contracts and must contain a `MessageId`; response mapping rejects an unsaved
message instead of emitting a nullable identity. Portable imports retain their
nullable pre-save identity so the save use case can allocate IDs.

## Value Object Policy

Use value objects and semantic aliases for values whose meaning matters at
boundaries: IDs, model references, object-storage keys, byte sizes, generation
telemetry, media properties, workflow contracts, and structured error payloads.

Inline text attachment display filenames use `TextAttachmentFilename`. Media
upload original filenames, download labels, and inline text attachment names are
separate contracts even though they are all user-facing strings.

Closed string sets must originate as Python `StrEnum` and be consumed from
generated frontend artifacts. Do not create parallel TypeScript unions for the
same contract.

## Model Identity

Provider-local model names are opaque. `ModelIdentifier` separates provider
identity from provider-local model identity so matching, display, migration, and
annotation behavior do not depend on incidental string formatting.
Public model references use `WireModelId`; provider adapters and model
management use `ProviderModelId`. `ProviderModelId` is not a frontend brand
while the frontend only displays provider-local values and submits or persists
public wire references. The semantic type policy's `decision_notes` record the
reason and the conditions that would trigger reconsidering that boundary.

User-facing model annotations and labels are user-owned metadata. Renames should
preserve identity and references rather than forcing broad data rewrites.

## Search Text Vs Display Text

`ChatMessage.text_content` (`SearchIndexText`) is a derived, search-index-only
field computed from `parts`; a `model_validator` enforces that callers cannot
supply it directly. It includes text-attachment content and is not a display
value — rendering it as message body text leaks attachment content into the
chat UI. The API wire schema does not expose `text_content`. Anything that
needs visible message text must derive it from `parts` (text parts only)
instead.

## Decision Content Parts

`decision_input` (user role) and `decision_output` (assistant role) are closed
typed content parts that record a System One request and its typed result in
`chat_messages.parts`. They reuse the System One score and noul questions and
all answer models; the stored choice question differs from the API form only in
carrying its options as an ordered list, because JSONB does not preserve object
key order and the order a user entered options in is meaningful. Request images stay ordinary
`ImagePart` values in the same user message, so media ownership and cleanup keep
one owner and no asset ID is duplicated inside Decision JSON.

The persisted state is text (JSON values are stored as deterministic JSON text),
and absent choice-option descriptions are stored as empty text. Nothing derived
from stored data depends on object key order: choice answers are summarized in
probability order. Both keep the
part intact through export formats that drop null values. No DDL migration is
needed: `parts` is a JSONB array with no per-type database constraint, so the
change is an additive logical-schema extension. Deploy backend and generated
frontend together; older closed-union readers cannot read saved Decision parts,
and downgrading after saving them is unsupported.

Decision is display and storage content, not implicit chat context. Whole
Decision messages, with their attachments and search-index text, are excluded
from provider payloads before any part mapping or media resolution on the
persisted-history, continuation, sessionless, and workflow-patch paths; the
single message conversion rejects a Decision part instead of mapping it. The
search index receives only the words a person wrote or a chosen option name
(`domain/value_objects/decision_search_text`). Copy keeps a frontend-owned
display summary that never reaches a provider.

## Decision Series Acceptance

A session graph either holds no Decision content or consists of Decision messages only, across every branch;
there is no stored session kind. `domain/services/decision_series_policy` owns the rule, and every writer
applies it to the persisted graph (siblings included) plus the messages it adds, inside its own transaction:
batch save, user and assistant message persistence for send, continuation persistence, and ZIP import (which
validates the parsed document before any media or database write). Normal chat generation, including retry,
regenerate, and continue, is rejected before provider inference when the session holds Decision content.

A user message holds exactly one `decision_input` plus optional images; an assistant message holds exactly one
`decision_output` whose direct parent is its input and whose model, question IDs, and answer variants match it.
An input may follow nothing, another input, or a result, so result deletion and input-only import leave runnable
histories. Rejections use `FIELD_INVALID`. The rule describes what the application can run today; supporting
mixed sessions later changes this policy and its UI consumers, and no stored data needs migration.

## Media Keys

Object-storage keys are domain values, not arbitrary strings. They must remain
printable ASCII, scoped by lifecycle state, and safe to pass through storage
providers. User-facing filenames belong in the database/API contract, not S3
metadata.

## Immutability

Prefer frozen Pydantic value objects for domain primitives and snapshots.
Mutation should happen through aggregate methods or use-case orchestration so
validation, audit, persistence, and generated contract behavior remain visible.
`ChatSession.revision` is part of that aggregate contract: callers present the
revision they observed, and repository/use-case orchestration advances it as a
monotonic persistence result. Infrastructure should not rewrite it as incidental
row metadata outside the aggregate mutation path.
