# Durable Settlement Ownership

Durable settlement runtime owns the transition from a persisted chat action to
backend canonical history. It exists so browser tabs, stream processes,
recovery workers, CLI clients, and operator flows do not invent their own
settlement authority.

## Source Of Truth

The promoted runtime semantic contract, generated API artifacts, semantic
fixtures, and owning checks are the exhaustive source of truth for current
fields, row identities, endpoint inventories, and cutover matrices. These docs
record the stable responsibility boundary and compatibility meaning. They do
not duplicate every fixture row, route, protected table, or generated schema
field.

Runtime code must preserve that separation:

- closed semantic identities such as session, message, action, revision,
  settlement generation, runtime version, write epoch, and cutover identifiers
  stay branded at I/O and frontend parser boundaries;
- generated clients and fixtures carry exhaustive closed vocabularies;
- owner docs explain why a value may be used, not every current value it may
  contain;
- independently owned checks reject missing, duplicate, unknown, or unowned
  contract rows instead of deriving expectations from the implementation being
  checked.

## Final Owner Map

| Area | Owner | Authority | Non-authority |
| --- | --- | --- | --- |
| Session graph and revision | Backend use case, repository, and database transaction | Persist graph, selection, and revision together | Current-tab visual continuity |
| Durable action | Lifecycle use case, repository, and database transaction | Open, claim, renew, stop, settle, expire, and delete durable work | Provider execution and UI apply |
| Settlement | Pure transition and transaction owner | Derive settled projection from locked graph and action state | Guess from events or frontend hints |
| Stream process | Request-scoped runtime | Provider execution, ready sampling, terminal command, and cleanup | Durable truth without action fences |
| Runtime history | Backend history use case | Return settled snapshot or payload-less unsettled status | Portable export/import document shape |
| Reconciliation | Session-scoped frontend facade | Trigger priority, transport, retry, validation, and apply request | Synthesizing canonical payload from hints |
| Canonical apply | Chat reducer plus revision coordinator | Commit tree, selection, and revision after exact acknowledgment | Applying stale or payload-less data |
| Upgrade handoff | App-global runtime contract owner | Close persisted mutation gate and dedupe upgrade-required reports | Inferring canonical chat state |
| Recovery | Mandatory supervisor and entrypoint | Sweep, readiness, fatal cleanup, and process result repair | Optional maintenance as correctness path |
| Write fence | Database trigger plus runtime transaction capability | Validate protected writes against current epoch | Expose epoch tokens to public clients |
| Cutover | Operator state machine and sealed ledger | Ordered proof, migration, and traffic reopen | Mixed-version protected writes |

Normal settled graph mutations and durable terminalization have distinct
settlement authority. A normal delete, including a non-durable continuation
that replaces its source, stages the post-mutation selection inside the graph
transaction; an inserted continuation is a backend-owned explicit successor.
A durable continuation keeps the admitted action's settlement unsettled while
its graph changes and lets terminalization alone publish the terminal selection
and action result. Neither path may write the other path's settlement phase.

## Compatibility Boundary

Durable settlement runtime changes are compatibility-sensitive even when they
do not alter user-visible copy. Runtime history, protected mutation routes,
generated clients, CLI consumers, and portable import/export consumers must move
through the same contract cutover. Frontend-only defaults or old-runtime
fallbacks must not recreate a retired shape.

Public clients may receive an explicit upgrade-required handoff when their
runtime contract version is incompatible. That handoff closes persisted
mutation gates for the running tab or process. It is not a request to infer a
new graph, retry with a guessed schema, or silently downgrade to display-query
data.

## Scope Boundary

This page does not own durable action lifecycle details, Stop completion,
runtime version fences, write epoch security, or ordered cutover operations.
Those operational contracts live in the action and operations pages linked from
the directory index.
