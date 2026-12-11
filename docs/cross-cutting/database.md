# Cross-Cutting / Database

PostgreSQL is the authoritative store for application state. The database
contract is defined by domain meaning, repository behavior, and database
provisioning rather than by documentation tables of every model field.

## Persistence Boundaries

Database models belong to infrastructure. Repositories map between those models
and domain entities/value objects. Use cases should not manipulate ORM models or
sessions directly.

Chat message content, media references, generation records, workflows, provider
configuration, system settings, users, and auth state all have domain meaning;
changes to their persisted shape should be treated as contract changes.
Browser auth sessions are authoritative database state. The database stores
session token hashes, expiry and revocation metadata, and refresh-session
linkage; the plain session token belongs only in the browser cookie transport.
Use cases own creation, replacement, and revocation through repositories behind
`UnitOfWorkInterface`.

Session deletion owns the database cascade order for runtime state. It deletes
workflow execution history and durable runtime headers before deleting chat
messages, so selected-leaf settlement rows cannot be transiently rewritten by
message foreign-key cleanup into a payload shape that violates the settlement
check constraint.

Message graph mutation has a separate ordering contract. A normal settled
mutation persists a valid post-mutation selection before deleting graph rows,
so foreign-key cleanup never serves as the selection decision. The session
revision claim, settlement generation, selected leaf or empty state, and graph
change commit or roll back as one transaction. Database constraints remain the
last integrity boundary; callers must not depend on a constraint failure to
repair or classify an otherwise valid deletion.

Persisted settings are validated by their configuration owner. Invalid stored
values fail reads rather than being defaulted or rewritten; correction is
explicit. See [Configuration](../backend/architecture/configuration.md) for the
settings contract.

The saved model selection follows a separate provider and model reference contract. A
`default_model` is either a qualified `provider_id/provider_model_id` wire value
or `null` for explicit re-selection. Runtime readers do not infer a provider
from a bare or unknown value. Provider deactivation or deletion clears matching
selections without choosing another provider. Retained rows older than the
current payload shape are not converted by repository reads; an explicit
migration or cutover is required before runtime use. See the
[Database Baseline](../backend/architecture/database_baseline.md#baseline-changes).

## Transactions

Use cases own transaction boundaries through `UnitOfWorkInterface`. Repositories
stage operations and return domain objects/projections; they do not independently
commit.

## Provisioning Overview

Fresh provisioning establishes the current database target before runtime
admission. Server startup does not provision or upgrade the database. Retained
database changes remain explicit operator-owned operations.

See the [Database Baseline](../backend/architecture/database_baseline.md) for
the supported fresh and retained database lifecycle, artifact repair, runtime
admission, credential separation, and database-owned runtime cutover contracts.

## Time And Metadata

Persisted datetimes should be normalized to UTC-aware values at the boundary.
Database metadata should support domain behavior and operations; avoid adding
columns that only mirror transient UI state.

## Security

Do not store secrets in plaintext. Queries should be expressed through
SQLAlchemy or repository APIs. Direct SQL strings passed to database execution
methods require a call-scoped `# lint: raw-sql-exempt - <reason>` comment that
states the database capability or operation that SQLAlchemy cannot express.
`lint:architecture:raw-sql` checks production code and new migration files;
SQLAlchemy metadata expressions such as server defaults and partial-index
predicates remain valid. Already-applied migrations are immutable and outside
the scan. The checker is intentionally syntax-based: a bare string variable
passed to an execution method is outside its detection contract, so new SQL
should be kept inline or built as SQLAlchemy expressions.
