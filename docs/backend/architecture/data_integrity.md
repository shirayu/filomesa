# Backend / Architecture / Data Integrity

This page records backend patterns for data integrity, cancellation safety, and
identifier typing that are architectural contracts. It should not duplicate
every repository, method, or aggregate currently implemented. Repository and
Unit of Work contracts live in
[repository_persistence.md](./repository_persistence.md).

## Query And Command Separation

Prefer focused repository methods over exposing query builders or ORM sessions.
Read methods may return projection models when callers do not need aggregate
behavior. Write methods should preserve aggregate invariants and leave commit
ownership to the use case.

## Runtime History Topology Failures

The canonical runtime history read validates the persisted message graph before
returning a settled selection. A `parent_chat_message_id` that cannot be
resolved within the session is a data-integrity failure and is reported as
`ChatErrorCode.INVALID_PARENT_RELATIONSHIP`, which maps to HTTP 422. Invalid
message identities, cycles, and selection-contract violations remain
`ServerErrorCode.INTERNAL_ERROR`; they indicate a malformed runtime contract
rather than a single unresolved parent relationship.

Batch writes of chat messages preserve immediate database self-FK constraints at
the application write owner. Before inserting a prepared batch, the owner
builds one dependency graph from `parent_chat_message_id`,
`continuation_source_message_id`, and `edited_source_message_id`. Only
references to messages in the same batch create edges; external references are
ready roots. A stable Kahn traversal selects ready messages by their original
input index, so every batch-local source is inserted before its dependent while
independent messages retain deterministic tie-breaking. A cycle across any of
the three columns is rejected before the first insert. Parent existence and
session resolution remain the responsibility of the existing relationship
validation and caller contract.

## Cancellation-Safe Persistence

Streaming and long-running operations must not lose already accepted state just
because the client disconnects. If persistence must survive cancellation, wrap
the critical operation with a bounded shield (`asyncio.shield` guarded by
`asyncio.wait_for`) or document a narrow exemption.

## Aggregate Pattern

Aggregates protect invariants inside a consistency boundary. Do not bypass an
aggregate by mutating persisted fragments from unrelated services. When a change
needs multiple aggregates, coordinate it in a use case and make the transaction
boundary obvious.

## Partial Updates

Patch-like APIs should distinguish omitted fields from explicit null/empty
values. Request models own field-presence tracking; use cases translate that
intent into aggregate operations. Avoid "merge dictionaries until it works"
logic at I/O boundaries.

For command-style updates that cover one bounded settings region, prefer
explicit intent fields over inferred patches. Secret-bearing settings must not
interpret a missing field, an empty string, a masked display value, and an
explicit clear operation as the same request. Model the difference in the
request contract so use cases receive an unambiguous command.

## Generation Recording

Generation records are snapshots of request conditions, result summary, and
telemetry. They exist so the UI and audits can understand how a message was
produced without replaying provider requests. Treat them as historical records:
changing future generation behavior must not rewrite old meaning.

## Type-Safe Identifiers

Identifiers that cross boundaries carry semantic meaning. Use the configured
semantic types and generated frontend brands for policy-covered IDs and byte
sizes. Keep UUID version decisions at the owning value object or contract
boundary instead of scattering validation.

Authentication, API routes, workflow payloads, and repository methods should
not each reinterpret the same identifier shape. Token encoding and HTTP path
serialization may emit strings for compatibility, but the domain-facing payload
or request model owns the semantic type after parsing. Manual conversions in
handlers are a signal that the boundary model is missing ownership.
