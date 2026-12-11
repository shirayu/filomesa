# Backend / Architecture / Database Baseline

This document owns database lifecycle details for fresh provisioning, retained
database upgrades, artifact repair, runtime admission, and database-side runtime
cutover. Cross-cutting persistence and transaction principles remain in
[Cross-Cutting / Database](../../cross-cutting/database.md).

Fresh provisioning creates the current database target and records a pending
installation state, while Alembic owns the
ordered revision graph and applied revision position. Application startup never
creates tables, stamps revisions, upgrades schemas, or installs database
artifacts. Provisioning must complete before a runtime process is admitted.

## Contract

- the supported database shape is the current SQLModel metadata plus current
  database artifacts installed during provisioning and the retained Alembic
  revision head;
- the Alembic root records the pre-migration shape without recreating
  provisioning-owned objects; retained changes use explicit revisions, while
  earlier pruned revisions remain unknown and unsupported;
- retained databases are never adopted implicitly by fresh initialization;
  versioned databases require the explicit reviewed upgrade workflow, while
  unversioned databases require recreation or an explicitly owned migration or
  cutover procedure;
- current non-metadata artifacts, such as trigger catalogs, security-definer
  functions, grants, and readiness functions, are installed during fresh
  provisioning; retained changes use explicit revision operations, and an
  already-current retained database repairs artifact drift through the
  explicit quiesced artifact-repair workflow;
- the current shape has no Provider Default column or index: provider rows
  expose Active state, while persisted user `default_model` values are a
  qualified `provider_id/provider_model_id` reference or `null`;
- `public.alembic_version` is the only Alembic-owned table excluded from current
  schema drift comparison.

## Boundaries

Infrastructure owns SQL and database-specific operations. Domain owns the
meaning of the persisted data after migration. Use cases should not contain
schema-upgrade logic.

## Baseline Changes

Database shape changes update the current model and provisioning artifact source
of truth directly. A change that cannot be expressed by SQLModel metadata must
belong to a current artifact installer owned by infrastructure. A revision that
changes retained databases records its historical operations explicitly and
must not import mutable current artifact builders. Autogenerate produces a
review candidate only: PostgreSQL functions, triggers, grants, roles, and data
migrations require explicit revision operations.

Authentication credentials are a separate persistence boundary from the user
profile. Fresh provisioning creates the local-credential owner alongside the
current user schema; the current schema has no password-hash column on
`users`. External identity storage is reserved by a unique `(issuer, subject)`
key, but federation login and account linking are not part of provisioning.
No retained-database credential backfill is present in the current Alembic
history; a database stamped with a removed revision is unsupported.

Fresh provisioning creates current metadata and artifacts, the runtime-write
epoch, and a `PENDING` installation state, then stamps the sole head last.
Provisioning does not create an administrator or complete installation; both belong
to the setup flow. Failure before the stamp leaves the database unversioned;
the supported recovery for that partial fresh database is recreation, not
resume or implicit adoption. Runtime may read the version row but cannot modify
it. Startup and health reject unversioned, older, unknown, and multiple revision
states without invoking Alembic mutation commands.

Installation completion is separate from administrator existence. Normal server
admission requires one valid singleton row with `COMPLETED`; it does not reopen
setup when administrators are removed. Fresh provisioning records `PENDING`,
and the setup flow owns completion. The current Alembic history does not seed
installation state for retained databases.

When a contract change requires generated frontend updates, run the generation
step after the backend source of truth changes and fix the resulting call sites.

Runtime readers consume only the current payload shapes. The current Alembic
history contains no retained payload conversion, including no user-settings
JSON normalization. Unsupported persisted payloads must be handled by an
explicitly owned migration or cutover before runtime admission; repository reads
do not provide a compatibility fallback.

## Startup Failure And Recovery

Database startup failures are admission signals, not invitations for the
application to mutate the database. The runtime process uses the runtime login
and runtime URL to verify connectivity, the current revision, schema and
artifact target, runtime permissions, and runtime write-epoch readiness. It
never initializes, stamps, upgrades, repairs artifacts, creates an administrator,
or rotates the write epoch during startup or read-only diagnosis.

The recovery owner follows the failure's boundary:

- A connection or runtime-role failure is investigated with the runtime URL and
  login. Provisioning access can confirm the database independently, but it
  cannot substitute for runtime admission.
- A known older revision is planned, applied with the provisioning owner after
  application writers are stopped, and checked again. An unversioned, unknown,
  or otherwise unsupported retained database is recreated only when disposable
  or handled by a separately reviewed migration or cutover procedure.
- Current schema or artifact drift is corrected by the reviewed owner-specific
  repair workflow. It is not silently fixed by startup and is not confused
  with an Alembic revision upgrade.
- A runtime write-epoch mismatch is checked through the secret-free diagnostic
  surface. Production rotation or repair uses ordered cutover; a disposable
  local database may be recreated and initialized with the intended token.

After the owner completes a permitted recovery, the operator reruns the
read-only checks before retrying the server. The repository wrappers for
database health, migration, artifact repair, and runtime-write health use the
provisioning URL; the runtime-permissions check, server startup, and diagnosis
use the runtime URL. `task db:check` combines these checks and is not a
substitute for the runtime startup contract. [CLI](../../cross-cutting/cli.md#database-url-behavior)
owns the command names and wrapper forms.

## Retained Database Upgrade

Migration planning accepts exactly one known current revision and returns the
sole forward path to the repository's single head without locking or changing
the database. Applying that plan is a provisioning-owner operation and requires
explicit confirmation that application traffic and background writers are
stopped. The runner re-resolves the path after acquiring its transaction-scoped
lock, passes its existing connection to Alembic, and keeps revision operations,
data changes, the version row, ACL normalization, and current-target post-checks
inside one PostgreSQL transaction.

The database migration contract check owns the single-head graph and rejects
imports from mutable current provisioning artifacts; it is not an execution
sandbox. Any future retained-database transformation must be implemented as an
explicit reviewed revision and tested for its transaction behavior and side
effects. History before the current no-op root is intentionally not retained,
because fresh provisioning builds the current metadata and stamps the head.

When the revision is already current but the current target has grant, function,
trigger, or runtime-permission drift, `task db:repair:artifacts --
--confirm-quiesced` reapplies the current artifact source of truth under the
provisioning owner. It is a separate operator mutation from Alembic upgrade and
requires application writers to be stopped.

There is no public downgrade workflow and quiesced operation is not Alembic
offline SQL generation. A failure before commit rolls the entire apply back. A
failure discovered after commit is recovered from the confirmed backup or with
a new reviewed forward revision. Live or nontransactional migration requires a
separate traffic, authority, and recovery contract.

## Ordered Runtime Cutover

Destructive runtime cutovers use the cutover ledger rather than operator memory.
The ledger's `migration` vocabulary describes a domain operation for moving
runtime traffic and protected durable state. It is not part of the legacy
database schema migration subsystem and must not be removed as schema migration
residue. The stable ordered-transition, preflight-freshness, forward-fix, and
operator-responsibility rules are owned by
[Runtime Cutover](../../cross-cutting/durable-settlement-runtime/runtime-cutover.md);
this section covers only the database-owned epoch permission model and legacy
backfill acceptance that page does not.

Protected runtime persistence uses a forward-only write epoch. The database
stores only the token digest and non-secret release identity; runtime
transactions carry the raw token only in a transaction-local setting. Rotation
therefore requires an ordered cutover: install and verify the complete trigger
catalog, conditionally activate the new epoch, then admit runtime traffic using
the matching credential. An old backend is not a rollback target after
activation; failures are repaired by a forward fix.

The runtime database role can execute protected data commands only through the
epoch fence and has no control-table, trigger-management, replication, or
operator-bypass authority. The operator role owns migration control state but
has no raw protected-data grant. The checked-in ownership fixture and real
PostgreSQL epoch integration tests jointly own the permission matrix and
trigger-catalog comparison.

The runtime and operator roles are `NOLOGIN` capability roles, not connection
identities. Deployment provisioning supplies two disjoint, non-owner,
non-superuser login principals, each a member of exactly one capability role.
Runtime and operator units of work validate `session_user`, reject privileged or
cross-role memberships, and bind the expected role with transaction-local
`SET ROLE` before repository access. A database owner or provisioning
credential is never an application runtime credential. Container and Taskfile
setup preserves this distinction by running provisioning with a provisioning URL
and admitting the server only with a runtime-login URL.
Runtime-write readiness is owned by normal server startup, not by an optional
operator command. After schema verification, startup uses the runtime database
role and a minimal `SECURITY DEFINER` readiness function to compare
`FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN` with the active database epoch before
protected writes are admitted. `db runtime-write-health` uses the same
secret-free contract as an operator diagnostic and repair confirmation command.
A missing or mismatched active epoch is repaired through ordered cutover in
production; disposable development volumes may be recreated and initialized
with the intended token.

The normal operator role cannot bypass the epoch trigger and cannot issue raw
protected-table DML. The exact migration entrypoint that must combine control
state with protected data is a separately provisioned, narrowly scoped
`SECURITY DEFINER` contract. Its function body, owner, executable grants,
search path, transaction checks, and positive/negative acceptance tests belong
to the ordered-cutover provisioning task; callers must not substitute an
operator session or a generic owner connection.

The operator role can reset one user's local password only through a separately
registered `SECURITY DEFINER` operation that replaces the local credential and
revokes that user's auth and refresh sessions in the caller's transaction. The
operator role holds no direct privilege on the user, credential, or session
tables, and the operation is executable by neither `PUBLIC` nor the runtime
role. The credential and session tables are outside the runtime epoch protected
inventory, so the operation neither changes nor bypasses the epoch triggers and
protected runtime writes keep requiring the epoch token. Fresh provisioning and
the explicit artifact repair install the same function, owner, search path, and
grants, and current-target verification reads them back against an independent
expectation; ordinary startup does not repair them.

Legacy durable-state backfill validates graph identity, parent/session
relationships, acyclicity, timestamp shape, and leaf availability before
creating control state. Invalid input aborts the entire migration. Valid
sessions select the greatest leaf by UTC creation time and message identity,
with an explicit empty selection for sessions without messages; migration does
not advance the session revision. The real-database legacy migration test owns
these acceptance cases.

See [Runtime Cutover](../../cross-cutting/durable-settlement-runtime/runtime-cutover.md)
for preflight freshness/replay rules and operator sequencing responsibilities,
which apply to this database's cutover the same way they apply to any other
ordered cutover.
