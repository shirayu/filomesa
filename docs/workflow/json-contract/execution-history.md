# Execution History

Execution history is the durable record of frontend workflow runtime decisions.
It exists for user visibility, repair, and debugging; it is not the execution
engine.

## Contract

History records should capture:

- workflow/event identity and trigger;
- run/session correlation;
- start/end timing and terminal status;
- step order, control outcomes, errors, and safe summaries;
- enough context to diagnose user-authored automation without replaying it.

Do not persist secrets, raw provider payloads, credentials, or arbitrary large
runtime objects.

Execution history is scoped to chat workflows and persisted chat sessions. Temp
chat executions may emit transient frontend diagnostics, but they are not
backend execution history. Saving a temp chat later must not backfill workflow
executions that happened before the chat became persisted.

One history record represents one executed workflow-event emission. Records may
share a `run_id` when multiple workflows or events run for the same originating
chat interaction; stream emissions are distinguished by an emission index rather
than by treating `run_id` as unique.

## Ownership

Frontend runtime emits history observations. Backend validates and persists them
through generated API contracts. UI consumers should treat the backend record as
authoritative.

Access is owner-scoped through the chat session owner. The current contract does
not introduce admin or support cross-user history reads; any future operational
read surface needs separate authorization rules and documentation.

## Compatibility

History shape changes affect UI, export/debug tooling, and stored data. Start
changes at the backend source model, regenerate frontend types, and migrate or
degrade gracefully for existing records when required.
