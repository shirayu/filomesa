# Backend / Architecture / Use Cases

Use cases turn a caller intent into application behavior. They are the normal
place for authorization that depends on application state, transaction
ownership, repository coordination, and mapping domain results into
application-facing models.

## Orchestration Contract

A use case should:

- accept validated input models or explicit typed arguments;
- acquire repositories through `UnitOfWorkInterface`;
- call domain behavior rather than mutating persistence shapes directly;
- commit only after all invariants and side effects for the unit of work are
  ready;
- raise `AppException` with canonical error codes for expected failures.

Use cases should not import FastAPI request/response types, SQLAlchemy models,
provider SDK types, or browser-facing generated TypeScript concepts.

## Transaction Ownership

The use case owns commit semantics. Repositories prepare and stage persistence
changes; they do not commit independently. If a use case coordinates multiple
repositories, the transaction boundary must cover the full consistency need.

Read-only use cases may use focused query interfaces when no cross-repository
transaction is needed, but that is an intentional boundary choice rather than
the default.

The admin user update use case owns the full update transaction. It obtains the
user repository from its UoW, constructs the infrastructure-free domain
service with the password service, and commits exactly once after the domain
service stages a valid update. The request dependency only composes these
ports; it does not own a request-scoped repository or commit.

## Domain Services

Domain services express domain decisions that do not naturally belong to one
entity. They must remain infrastructure-free. If a decision requires an external
client, database query, or framework object, keep that coordination in the use
case or infrastructure adapter and pass only validated domain values inward.

## Model Reference Boundary

Model references accepted from clients are not trusted provider identities until
validated. Use cases should normalize and validate model references through the
domain model and provider configuration boundary before constructing provider
requests.

## Media Representation Boundary

Media use cases own the policy for choosing stored representations, validating
reference state, and cleaning up failed writes. Storage adapters own bytes and
object operations; they do not decide which media asset state is valid for a
chat operation.

Chat send and continuation use cases validate media capabilities before
provider execution. Image parts require `image_input`; persisted input audio
parts require `audio_input` unless the capability is unknown, and their MIME
type must have a provider format in the generated audio contract. Audio assets
have only an original variant: display, full, and download media representations
all serve that variant, while provider bytes use the download representation.
The provider adapter owns the final payload translation.

## Workflow Use Cases

Workflow CRUD/import/export uses backend validation as the source of truth.
Invalid stored workflow payloads are repairable data: listing should degrade
gracefully where documented, and update/delete paths should allow users to
repair or remove invalid records without requiring successful materialization.

Workflow execution-history use cases persist frontend runtime observations as
application records. They do not execute workflows on the backend.

## System Configuration Use Cases

System configuration use cases mediate operator-managed runtime policy. They
must validate through domain configuration models and preserve the ownership
split between deployment environment, bootstrap values, and database-owned
settings.

## Auxiliary Telemetry Use Cases

Use cases that report optional, best-effort provider telemetry (for example
runtime performance stats) must distinguish three outcomes in the response
payload rather than colliding them into one: capability not supported by this
provider, capability supported but currently unavailable, and the provider
itself not resolvable. Only the last case is an `AppException`; the first two
are normal `200 OK` outcomes so a telemetry gap never fails an otherwise
successful provider lookup.

## Admin Settings Use Cases

The admin settings HTTP API is split into region-owned update commands: one
use case per browser-managed settings region. The admin settings router
(`filomesa/presentation/api/admin/settings/`) owns the set of regions, and each
region has its own route and request schema.
Each command use case re-reads the persisted configuration immediately before
writing its own region back, rather than accepting a full configuration
payload from the caller. This means a command never re-sends or overwrites
another region's value from a stale read, so two admin operations touching
different regions cannot roll back each other's changes even without
coordinating on the client side. A single process-wide lock still serializes
writes to guard the read-modify-write step within one region.

A separate whole-configuration use case serves operator callers that
legitimately need to read-modify-write the entire configuration (for example,
scripted migrations or bulk restores). It is reached through the admin-only
`PUT /settings/internal/full` route, which is excluded from the OpenAPI schema
and is the HTTP path the `server-config` CLI uses. Logging settings remain in
that operator-owned contract and are not reachable from the browser-facing
admin settings regions.

## Focused Use Case Areas

Focused contracts describe [durable export jobs](export-jobs.md), [scheduled
maintenance](../../cross-cutting/maintenance.md), [runtime
cutover](../../cross-cutting/durable-settlement-runtime/runtime-cutover.md), [user
expiration](../../cross-cutting/user-expiration.md), and the [System One
API](../../cross-cutting/system-one-api.md).

## Assistant Continuation Ownership

`ContinueAssistantMessageUseCase` saves the continuation as a sibling of the
source message (`parent_chat_message_id` matches the source's parent), not as
its descendant. Deleting the source branch afterward therefore cannot
cascade-delete the continuation; the two are independent nodes in the message
tree that happen to share provider-request history.

## Save Batch Parent Reference Validation

`validate_parent_relationships` (`filomesa/usecase/common/chat.py`), called
from `SaveChatMessagesUseCase`, rejects any `parent_chat_message_id` that does
not resolve to either a message in the same save batch or an existing message
already sent in that batch (`existing_message_pairs`, built by
`SaveChatMessagesUseCase._separate_messages` for appends to an existing
session). A reference resolving to neither is treated as a dangling reference
and raises `ChatErrorCode.INVALID_PARENT_RELATIONSHIP` before the batch
reaches the database, rather than relying solely on the `parent_chat_message_id`
foreign-key constraint to reject it at INSERT time. Normal send, edit, and
branch-continuation flows resend full ancestor chains and so never hit this
path; it exists primarily to reject malformed batches such as a chat import
file whose `parent_chat_message_id` values do not correspond to any message
actually present in the file (see
[Chat Content](../../frontend/architecture/chat/content.md) for the import-side
id remap and previous-message fallback that this validation backstops).

## Session Generation Statistics

`GetChatSessionStatisticsUseCase` computes totals over one owned session at read
time from its saved messages; nothing is stored or cached. The scope is every
branch, not the visible path, so switching branches does not change the result.
Only messages that still exist count: deleting an answer lowers the totals, and
a delete-source replay snapshot is never counted as a generation of its own.
A value that no counted generation recorded is reported as absent rather than
zero. `ChatSessionStatistics` owns the per-field definitions.
