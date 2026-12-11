# Runtime Cutover

Runtime cutover is the operator-owned production path for changing the active
runtime write credential, protected runtime state, or traffic target while
preserving durable settlement state. It is not fresh database initialization,
routine startup readiness, or an old-schema upgrade mechanism.

## Ledger Identity

Cutover state lives in a persisted operator ledger. The immutable migration
identity binds the cutover, environment, runtime contract version, write epoch,
source schema, target schema, and migration plan digest. A release attempt
identity then binds a generation, target commit, and deployment set to that
same migration identity.

Changing schema, data migration plan, runtime version, or epoch requires a new
cutover identity and new backup and preflight proof. Application-only forward
fixes keep the migration identity and advance exactly one release generation.

## Ordered Transitions

Normal cutover drains old writers, records a backup, seals a preflight artifact,
consumes that artifact while migrating and activating the epoch in one database
transaction, confirms startup recovery, confirms consumers and readiness, opens
traffic through a two-phase gateway effect, then completes with runtime smoke
proof.

Gateway changes are not atomic with database transactions. The ledger records
intent before external mutation and requires authoritative gateway generation
or read-back proof for confirmation. After a crash, operators resume from the
ledger identity and proof. They do not infer traffic state from adapter return
values or elapsed time.

Traffic close follows the same two-phase rule. A close failure is a fatal
operator result and leaves the ledger in a state that requires explicit retry;
it is never treated as closed by assumption.

## Preflight Freshness

Preflight artifacts are one-shot, sealed by database row identity and canonical
JSON hash, and valid only until their database-clock expiry. The migration
command consumes the nonce and performs migration and epoch activation in the
same transaction. Rollback restores nonce availability and all protected-write
effects. Expired, replayed, superseded, tampered, wrong-identity, or stale
preflight artifacts are rejected without performing migration effects.

## Forward Fix

A forward fix is only for application changes that preserve schema, migration
plan, runtime version, and epoch. The new release manifest and database
manifest must independently prove those invariants. The new generation restarts
recovery, consumer publication, readiness, and traffic opening from the
post-migration ledger state.

If the repair needs a different schema, data migration, runtime version, or
epoch, the current cutover creates exactly one successor cutover and becomes
superseded. New epoch protected writes are forward-only; after admission the
system does not roll back to an old deployment.

The cutover oracle, generated command vocabulary, operator CLI, and acceptance
checks own the exhaustive state and command rows. This document owns the
stable operations rule: cutover is ordered, proof-bound, secret-safe, and
forward-only.
