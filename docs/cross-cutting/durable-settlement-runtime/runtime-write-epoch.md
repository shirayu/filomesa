# Runtime Write Epoch

The runtime write epoch is the database fence for protected durable settlement
writes. It separates public and background runtime authority from operator
cutover authority and keeps epoch secrets out of public clients and artifacts.

## Protected Writes

Protected runtime tables cover canonical chat graph state, workflow execution
history, settlement headers, and durable action lifecycle rows. Insert, update,
and delete operations on protected tables require the active epoch token in the
current transaction. Session delete cascades use the same transaction-local
epoch and do not bypass triggers.

Runtime lifecycle commands also prove the action's bound epoch in their exact
conditional predicate. The database trigger is an ambient gate and does not
replace owner, fence, revision, deadline, or action-binding proof.

## Secret Boundary

Operators generate a high-entropy epoch token for a cutover. The database
stores only non-secret epoch identity and a digest. Runtime deployments receive
the raw token as a secret. Public APIs, browser code, CLI output, logs,
generated artifacts, fixtures, and docs must not expose raw tokens or stored
digests.

Only the runtime-write unit of work sets the transaction-local epoch token for
public requests, stream work, mandatory recovery, and internal maintenance.
Any production caller whose operation can cascade-delete protected data belongs
to this boundary as well: the admin user deletion API, stale-session
maintenance, and the final deletion transaction of the manual UI check-user CLI each use
their registered runtime-write capability. A generic unit of work has no
protected command repositories. Operator units of work own ledger and migration
control state but do not expose protected runtime commands.
The maintenance stale-session caller uses the `MAINTENANCE` issuer with the
fixed owner identity `maintenance-cleanup-old-sessions`, while the manual UI
check-user deletion CLI uses the `MANUAL_UI_CHECK_CLI` issuer with
`manual-ui-check-user-delete`, and the scheduled expired browser-check user
cleanup uses the `BROWSER_CHECK_CLEANUP` issuer for the
`browser-check-user-cleanup` command with
`maintenance-cleanup-expired-browser-check-users`; these
non-secret owner proofs are paired with closed issuer/command registrations.

## Role Boundary

Runtime and operator roles are credentialless capability roles. Runtime login
principals are members of only the runtime role. Operator login principals are
members of only the operator role. Neither side is a superuser, table owner,
schema owner, replication user, or role creator.

Runtime and operator unit-of-work factories verify the login identity,
opposite-role non-membership, and expected capability role before repository
access. Real-database acceptance uses production connection factories and
separate credentials; test-only role switching on an owner connection is not
proof of this boundary.

The only operator exception is the registered forward-only migration entry
point installed by provisioning ownership. It runs a fixed security-definer
operation for backfill, trigger install, preflight consumption, and epoch
activation in one transaction. It does not accept arbitrary SQL, ordinary
repositories, or public route access.

The operator password reset operation is not an epoch exception. It writes only
credential and session tables outside the protected inventory, leaves the
trigger catalog unchanged, and cannot be used to write protected tables;
protected runtime writes keep requiring the epoch token.

See [Database](../database.md) and [Repository And Unit Of Work](../../backend/architecture/repository_persistence.md)
for the deployment and repository contracts that consume this fence.
