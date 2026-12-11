# Backend / Architecture / Repository And Unit Of Work

This page records repository, transaction-boundary, and persisted-mutation
contracts that are architectural. It should not duplicate every repository,
method, or aggregate currently implemented.

Repository Protocols live in the domain layer because they describe persistence
needs in domain language. Implementations live in infrastructure.

Use cases access repositories through `UnitOfWorkInterface`. This gives one
owner for transaction boundaries and makes cross-repository behavior explicit.
Direct repository injection is reserved for documented cases where no
transactional boundary exists, such as file-backed preset reads.

Rules:

| concern | rule |
| --- | --- |
| Transaction ownership | Use cases decide when to commit. |
| Repository behavior | Repositories do not commit independently. |
| Return values | Repositories return domain entities/value objects, not ORM models. |
| New repository Protocols | Register them on `UnitOfWorkInterface` or add a reasoned `# lint: uow-exempt - <reason>`. |

Interface-segregation measurement discovers domain Repository Protocols while
excluding `UnitOfWorkInterface`: transaction lifecycle methods are not
repository operations. A low method-usage rate can identify a contract for
review, but does not by itself establish that the contract has unrelated
responsibilities. Keep a Protocol when its methods participate in one domain
lifecycle and transaction boundary; split it when method meaning, actor, state
transition, or transaction requirements establish distinct responsibilities.

The chat message persistence owner orders a prepared batch before calling the
command repository. The order is a stable topological order over all three
`chat_messages` self-FKs (`parent_chat_message_id`,
`continuation_source_message_id`, and `edited_source_message_id`), using input
index as the ready-queue tie-breaker. This application-level ordering is part
of `save_prepared_messages`'s internal contract and keeps immediate FK checks
valid without changing database constraints or repository signatures. Cycles
are rejected before any command call; references outside the batch do not add
ordering edges.

User update commands follow this boundary explicitly: `UpdateUserUseCase`
creates the domain service from the active UoW repository, stages the mutation,
and commits once after the domain decision succeeds. A repository flush makes
the change available inside its transaction only; the use case commit is the
proof that another database session may observe it. Any expected or unexpected
failure before commit leaves the UoW exit path responsible for rollback.

Media message-link deletion and recording `MediaAssetModel.unreferenced_since`
share the same UoW transaction. The cleanup repository resolves affected asset
variants, then records the database execution time only for persistent assets
with no remaining message links; it preserves an existing timestamp. Message,
branch, and session deletion callers perform this command before their single
commit. Saving a persistent asset reference clears the timestamp while holding
the asset row lock, so rollback cannot leave an orphaning fact without its link
deletion and re-reference cannot leave stale cleanup state.

## Runtime Write Capabilities

Protected runtime commands require an epoch-bound unit of work issued by a
registered runtime owner. Public requests, background stream work, and
mandatory recovery each have a distinct issuer. The public issuer additionally
requires the sealed route-registration proof, so replacing its provider with a
generic unit of work fails closed before repository access.

Generic units of work expose queries and unprotected commands but reject
protected command repositories. Operator units of work expose migration
control state but not protected runtime commands. Operator construction belongs
to the database CLI composition root and must remain unreachable from
application dependency injection and public routes.

The operator unit of work also exposes the registered password reset operation,
which is rejected by every other unit of work. Callers supply an already hashed
password; hashing policy and the reset command surface belong to the password
storage owner, not to the persistence adapter.

Runtime and operator units of work also own database identity binding. Before
repository access they verify that the connection login is an unprivileged,
non-owning member of exactly the expected `NOLOGIN` capability role, reject
membership in the opposite role, and bind the expected role for the
transaction. Tests that merely call `SET ROLE` on an owner connection do not
prove this production boundary; real-database acceptance uses separate login
credentials and the production unit-of-work factories.

The checked-in ownership fixture is the independent expectation for runtime
and operator command registration. The runtime-write contract test owns its
exact comparison and verifies that the two command sets remain disjoint.

For user-owned resources, repository contracts should make the owner scope hard
to forget. Prefer methods that accept both the authenticated owner and the
resource ID, or child-resource methods scoped by a parent whose ownership has
already been verified. ID-only methods are reserved for authentication,
admin/maintenance/recovery, global uniqueness checks, and helper code that
immediately performs the missing ownership distinction.

When a user-owned aggregate has optimistic concurrency, command repositories
should use an owner-scoped conditional mutation: the resource ID, owner ID, and
expected revision are evaluated in the same database write condition, and the
affected row count or returned row decides success. This applies to update,
delete, and finalization-style commands. A follow-up lookup may classify
not-found, access-denied, or conflict for stable errors, but it must not be the
condition that makes the mutation safe.

Callers must not predict a follow-up revision by adding an offset to an expected
revision. The use-case or repository operation that actually changes canonical
state returns the next revision baton for any subsequent persisted mutation. An
idempotent retry that finds the same already-persisted message is a no-op and
does not advance the session revision. Message ID existence alone is not enough
to prove idempotency: retry classification must compare the persisted payload
identity, including role, content parts, parent/source references, and
generation record fields, while ignoring transient creation timestamps.
When a retry spans multiple aggregate revisions, payload identity is only the
message-level proof. A shared use-case helper must also enforce the aggregate
retry window that proves no unrelated session mutation advanced between the
original attempt and the replay, so save, send, continuation, and abort-partial
retry paths cannot drift into different stale-conflict exceptions.
The closed persisted mutation policy owns which runtime strategy a chat
mutation may use. Persisted mutation executors require an explicit policy ID,
caller kind, persisted step kind, and evidence source, and reject any
combination that disagrees with the catalog before invoking a command. The
retry/no-op executor owns payload-identity verification, the aggregate retry
window, the conditional revision bump, and success evidence. Separate executor
families own create-only commands, simple-conflict commands, and internal
caller outcomes, so those scopes cannot accidentally borrow retry semantics.
Mutations without a stable payload identity and aggregate retry window, such as
title update and simple delete, stay on simple conflict semantics.

Executor success results always carry backend-owned evidence, even when the presentation adapter does not expose that evidence
in its HTTP response. Streaming adapters expose the same evidence model through generated contracts; the frontend consumes
persisted facts without selecting backend policy. A new graph command such as branch delete must add its policy ID, step,
caller, evidence source, and strategy together before it can select an executor family.

For sibling-branch deletion, the public command carries one target message, not a client-computed sibling list. The backend
derives the canonical sibling roots and unique descendant set, uses that same delete plan for the atomic command and response statistics, and advances the aggregate revision once.

Normal settled graph deletion is one unit-of-work mutation. The domain decides the valid post-mutation selection from the canonical graph, removed identities, and any backend-owned explicit successor. After the session revision claim, the repository
stages that selection and its settlement generation before removing message rows, then the use case commits the graph, settlement, and revision together. A surviving selected leaf stays selected; otherwise the canonical remaining leaf is selected,
and only an empty graph receives an empty selection. Competing mutations have one complete winner; losers report the canonical revision conflict without a partial graph or settlement write.

Caller kinds identify backend-observable adapter or action provenance, not the
physical client application. Browser and CLI saves share the session-save API
caller because they enter through the same route adapter, while the dedicated
import route has a distinct caller. Presentation adapters pass this value as a
required use-case input; public payloads or headers must not self-report an
internal caller kind.

Backend route adapters own caller intent for new aggregate creation. Browser
request bodies must not choose persisted mutation policy IDs or create/import
intent fields directly; the presentation route or CLI adapter injects the
backend-owned caller intent before the use case reaches the policy boundary.

Persisted stream metadata is the backend-owned proof that a stream persistence
step reached canonical state. The metadata may include both the legacy
persisted-message payload and step-keyed runtime evidence. Runtime evidence is
exported through generated API contracts so policy-covered IDs, revisions, and
closed value sets keep their semantic types at the frontend boundary. Frontend
code may use `persisted_step_kind`, `source`, `session_id`,
`session_revision`, and the target message/source IDs as proof inputs, but it
must not reimplement the backend mutation policy from `mutation_id`,
`conflict_policy`, `caller_kind`, or `replayed`. Multi-step actions report
evidence per step so a send turn can prove the user-message persistence
separately from the assistant finalization. Step-keyed evidence maps must keep
their key and embedded `persisted_step_kind` aligned; a mismatched key/payload
pair is malformed evidence, not a frontend policy choice. Target IDs in the
evidence identify the message or deleted source that the backend actually
persisted or verified during replay, and frontend save-status code may compare
those IDs to the UI action target without re-evaluating retry/no-op policy.
Abort partials keep one internal policy ID today, but outward evidence splits
send abort and continuation abort into distinct persisted step kinds.

A persisted send or continuation coordinates its initial graph mutation,
revision bump, durable open, and provider claim in one unit-of-work transaction.
The durable action lifecycle and Stop/process ownership are defined by
[Durable Actions](../../cross-cutting/durable-settlement-runtime/durable-actions.md)
and [Stop And Stream Process](../../cross-cutting/durable-settlement-runtime/stop-and-stream-process.md).
Runtime history is read-only and is owned by
[Runtime History](../../cross-cutting/durable-settlement-runtime/runtime-history.md).
Repository and lifecycle tests own persistence and concurrency evidence.

Continuation with source deletion is still one continuation persistence command.
The first successful attempt records a backend-internal replay identity snapshot
on the persisted assistant message while the source row still exists: the
deleted source identity (ID, parent, role, semantic parts, generation record)
the effective source identity selected by the optional edit, and the
continuation result identity. When an idempotent replay arrives after the source
row is gone, replay success requires the replay request's edited-source state
and value to match that persisted effective source identity exactly. The
snapshot must also match the existing assistant row and requested deleted
source ID inside the aggregate retry window. Prefix containment is only a
cross-field invariant between the persisted effective source and continuation
result; it is not request identity. The deleted-source ID marker alone is never
sufficient proof, and rows persisted before the snapshot existed fail closed as
missing proof instead of falling back to marker comparison. The snapshot is a
backend replay proof only: it is not exposed through public API schemas, SSE
metadata, or generated frontend artifacts, and UI saved-status decisions keep
using `deleted_source_message_id` plus persisted step evidence. Request intent
constrains replay identity but is not proof that a previous retry-safe
persistence step deleted the source.

Owner-scope lint grows resource by resource. Chat sessions, chat use cases,
and API keys already have rules (`lint:architecture:chat-session-ownership-filter`,
`lint:architecture:chat-usecase-owner-scope`, and
`lint:architecture:api-key-owner-scope`). Add a rule for another resource only after
the repository Protocol exposes a safe method shape, normal use cases have
moved to it, and legitimate ID-only exceptions can be named. Until then, tests
and focused reviews are preferable to a broad rule that forces noisy exemptions.
