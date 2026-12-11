# Backend / Architecture / Export Jobs

Whole-account chat export is a durable, user-owned workflow. It exists for
exports whose size and session count make a single synchronous request
unsuitable. The job contract separates admission, execution, status
observation, artifact delivery, and expiry so that none of those concerns
depends on the lifetime of the request that created the job.

## Ownership Boundary

The persisted export-job state is the source of truth for a job. Process-local
execution state is only a worker detail; it is not the status contract and must
not be required to answer an authenticated status or download request.

The export job runtime owns:

- creating an export request for the authenticated user and admitting it for
  execution;
- advancing the durable lifecycle while the archive is built;
- recovering jobs whose execution lease is no longer alive; and
- exposing owner-scoped history, status, cancellation, deletion, and completed-artifact delivery.

The export use cases own repository access and transaction boundaries. The
storage adapter owns archive bytes and object operations. Neither layer
publishes storage keys or raw exception details as part of the job status
contract. User ownership is checked before recovery or artifact access, and a
job belonging to another user is indistinguishable from a missing job at the
API boundary.

This is an export-specific durable workflow, not a general-purpose job
registry. A future durable workflow with different lifecycle or recovery
semantics requires its own contract decision rather than silently widening
this one.

## Lifecycle And Recovery

A newly admitted job is pending, is claimed once for execution, and then
becomes running. A running job periodically renews its database-backed
heartbeat. A user cancellation changes pending or running to
`cancel_requested`; the runner or maintenance recovery deletes the
deterministic archive key and only then conditionally settles the row as
`cancelled`. The terminal states are `cancelled`, `done`, and `failed`.
Conditional state transitions ensure concurrent completion, cancellation, and
recovery cannot overwrite one another.

The completed archive may be a valid partial result when the configured
whole-account archive limit is reached. That outcome remains a successful
downloadable job with an explicit closed outcome value. Processing failures
and graceful-shutdown interruption are failed outcomes; their persisted error
is a safe vocabulary value rather than exception text.

Startup performs stale export-job recovery before the application is ready.
Status reads also perform lazy recovery for the owner-visible job. Recovery
uses database time and conditional updates, and terminalizes stale work as
failed so it is not silently rerun after a process restart. The user can
submit a new export after such a failure. The optional maintenance scheduler
does not disable or replace this startup guarantee.

During graceful shutdown, the export runner gets the shared shutdown grace
period. Work that cannot finish in that period is cancelled and attempts to
record an interrupted terminal state; if that write is unavailable, the
heartbeat-based recovery path remains authoritative.

## Configuration And Artifact Retention

Export retention and the maximum whole-account archive size are database-owned
system configuration. Administrators change them through the existing export
settings surface. Each job snapshots both values at admission, so a later
settings change affects new jobs only and cannot change the expiry or size
contract of an existing job.

An archive and its terminal job record are retained only until the job's
snapshot-based expiry. The cleanup path deletes the object before deleting the
record. A storage failure leaves the record available for a later retry, and
object deletion is idempotent so a record-delete failure is also recoverable.
The cleanup path is the only connection between export jobs and the existing
periodic maintenance scheduler; it does not execute user-created export jobs.

The storage key is an internal persistence detail. Downloads are available only
for an unexpired completed job owned by the caller and are delivered as an
archive response with a server-selected filename. The history query is also
owner-scoped, excludes rows at or past their database-clock expiry, returns
active jobs before terminal history, and uses a stable created-time/job-id
ordering. At most one pending, running, or cancellation-requested job may
exist for one user; the database partial unique index is the admission guard.

Users may delete only unexpired terminal rows. The storage object is deleted
before the row, and storage failure leaves the row available for retry. A
foreign, missing, or expired job is intentionally indistinguishable at the API
boundary.

## Separation From Existing Background Work

`BackgroundTaskSupervisor` remains responsible for short-lived process-local
fire-and-forget work and its shutdown handling. Its task metadata is not a
durable user-job store and is not used for export status, recovery, or
download authorization.

`InProcessMaintenanceScheduler` remains responsible for fixed interval
maintenance work, including expired export-archive cleanup. It is not the
admission or execution owner for user-triggered export jobs. This separation
keeps request-driven durable state, periodic housekeeping, and short-lived
background work under distinct contracts while allowing each to use the
transaction and storage boundaries appropriate to its responsibility.
