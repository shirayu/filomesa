# Cross-Cutting / Maintenance

Maintenance jobs run background work without blocking request handling. They are
application behavior with infrastructure scheduling, not arbitrary detached
threads.

## Job Contract

Jobs implement the maintenance job Protocol and return structured results. A job
context should contain only stable execution metadata, not loggers, event loops,
or infrastructure clients.

Normal job outcomes are success or skipped. Exceptions, timeouts, and
cancellation are recorded by the scheduler as failed/cancelled outcomes. Partial
failures inside a job should be expressed in the structured result summary.
Jobs that mutate persisted chat sessions use the same revision contract as
interactive callers. Revision conflicts are item-level partial failures unless a
job defines a narrower recovery contract, and the structured result summary must
make those failures visible through counts or messages.
When a maintenance job delegates to an interactive use case, the maintenance
caller policy stays explicit. For stale chat-session cleanup, the job uses the
normal session delete executor per item with a maintenance caller kind, while a
separate internal item-outcome executor owns how not-found races, unsuccessful
responses, and per-item failures are counted. The caller-outcome policy cannot
be passed to the delete executor, and the actual delete policy cannot be used
to classify the maintenance batch outcome.

Jobs that access repositories receive a UnitOfWork factory from the presentation
composition root and create one UnitOfWork per invocation. The factory must
return a fresh mutable instance, including when different scheduled jobs run at
the same time; a UnitOfWork is never shared through scheduler registration.
Use cases continue to own their transaction boundaries, while the generic
scheduler remains unaware of UnitOfWork lifecycle.

User-triggered whole-account export is a separate durable workflow. Its
persisted lifecycle, startup/lazy recovery, owner-scoped observation, and
artifact retention are documented in [Export Jobs](../backend/architecture/export-jobs.md).
The maintenance scheduler participates only in deleting expired export
artifacts; it does not admit or execute the user-triggered jobs.

Stale-session cleanup is the maintenance job that can cascade-delete protected
chat data. It receives the maintenance-specific runtime-write capability and
creates a fresh transaction for its retention query and for each session
deletion. Media scanning and orphan, temporary-asset, and model-lease jobs keep
the generic UnitOfWork boundary; pending-media cleanup has no UnitOfWork.

Expired browser-check cleanup is a separate runtime-write-owned job. Each
candidate is selected with `FOR UPDATE SKIP LOCKED` using the database server
clock and a fresh UnitOfWork. Storage prefix deletion is attempted before the
user row deletion; the row and its session/history cascade remain when storage
or database cleanup fails, allowing a later run to retry. The candidate query
is closed to the `browser-check-` username prefix and non-null expired
timestamps, so ordinary users and the fixed `dev-debug-user` and
`manual-ui-check-user` accounts are outside this job's ownership. The global
maintenance switch and this job's `enabled` setting must both be true for the
scheduled recovery guarantee. Its interval, startup delay, and timeout are
deployment-owned scheduler controls exposed as read-only maintenance settings.
Its batch size is a database-owned execution limit that administrators edit
with the other maintenance execution limits.

## Expired Runtime Records

One job, `cleanup_expired_runtime_records`, owns deletion of runtime rows that
outlive their purpose. Each target has its own database-owned retention setting
and is left untouched while that setting is unset, which is the shipped state:
deletion is irreversible, so an administrator opts in per target. The job itself
is enabled by default, so saving a retention value is enough to start deletion;
a deployment can switch the whole job off in its environment.

Device labels (`auth_session_device_info`) have no user column or foreign key,
so they survive the deletion of their sessions, including the cascade from user
deletion. A label is deleted once no refresh session and no access session
carries its token family and it is older than the retention. A label and its
sessions are written in one transaction, and token family ids are never reused,
so a live session cannot lose its label.

Model leases (`model_leases`) are deleted once their expiry is older than the
retention; every lease operation already treats an expired lease as unusable.
A row locked by a concurrent lease operation is skipped until a later run.
Acquire command snapshots (`model_lease_commands`) are deliberately retained:
a retried `command_id` replays its original result with no time limit, so no
point exists after which deleting a snapshot is safe. Bounding that table needs
a finite replay window in the lease protocol first.

Expired access sessions (`auth_sessions`) are deleted once their expiry is
older than the retention. Refresh sessions (`refresh_sessions`) are deleted per
token family: only when no refresh or access session of the family expires at or
after the cutoff. Reusing an old refresh token revokes its whole family even
after that token expired, so its row is kept while anything remains to revoke.
This holds for every retention value, so the setting needs no lower bound.
Once a row is gone, presenting its token reports an invalid token rather than an
expired one.

## Scheduler Contract

The in-process scheduler owns interval execution, startup delay, per-job timeout,
non-overlap for the same job, and graceful shutdown. One failing job must not
stop unrelated jobs. A timeout/failure affects that run only; the next scheduled
run remains eligible.

## Background Tasks

Short-lived fire-and-forget cleanup tasks run through the background task
supervisor so exceptions are isolated and shutdown can wait for in-flight work.
New submissions after shutdown begins must be rejected predictably and callers
must close rejected coroutines.

## Lifecycle

Maintenance starts after core services are initialized. Shutdown stops scheduled
jobs before the background task supervisor so stream finalizers can still submit
cleanup while scheduled jobs wind down. This ordering is covered by
`test_shutdown_stops_scheduler_before_background_supervisor`.

The runtime supervisor owns readiness and one lifecycle generation. Readiness
becomes true only after all startup resources succeed and becomes false before
any clean or fatal cleanup begins. Startup and runtime fatal causes retain the
first primary identity; cleanup failures are secondary. Partial startup and
normal shutdown both close initialized HTTP, database, media, scheduler, and
background-task resources before producing the terminal zero or nonzero result.

## Mandatory Recovery Sweep

Every startup runs a mandatory recovery sweep after core services initialize
and before the supervisor can report `startup-succeeded`. The sweep expires
durable actions whose claim or lease window has already lapsed, through the
same fallback settlement path an interactive stop or expiry would use, so it
never invents a selection the settlement contract doesn't already own. A
fallback mismatch during the sweep is fatal: it aborts the sweep and the
supervisor treats it as a startup failure, entering fatal cleanup instead of
becoming ready.

The sweep is owned by the presentation composition root, not by
`infrastructure/server/lifecycle.py`: `create_app` accepts a
`recovery_sweep_runner` callback stored on `app.state`, so infrastructure
never imports presentation or usecase code directly to trigger it. This
keeps the sweep's Clean Architecture boundary the same shape as router and
maintenance-job registration.

The sweep is independent of `MaintenanceSettings` (the optional in-process
scheduler and its per-job `enabled` flags). It uses the dedicated `recovery`
runtime-write capability issuer, runs regardless of whether the optional
maintenance scheduler is enabled or even initialized, and always completes
before `start_maintenance_scheduler` runs. Optional maintenance configuration
must never be used to disable, delay, or replace it.
The durable action settlement boundary consumed by the sweep is documented in
[Durable Actions](durable-settlement-runtime/durable-actions.md), and the
runtime write capability is documented in
[Runtime Write Epoch](durable-settlement-runtime/runtime-write-epoch.md).

## Fatal Consumer

Runtime fatal causes enter the same supervisor lifecycle as start and stop.
Bounded cleanup starts only for the cause that wins the transition to fatal
stopping; duplicates and causes arriving after another shutdown path has taken
ownership do not start another cleanup pass. If cleanup exceeds its configured
grace period, shutdown still reaches a fatal terminal result instead of hanging.

A fallback-settlement mismatch crosses the supervisor boundary only as a fixed
cause identity, never with settlement payload or history content. The triggering
request continues to fail with its original exception.

## Process Exit and Resource Ownership

The supervisor's terminal result owns process exit: a clean stop exits normally,
while startup or runtime fatal exits with failure. Normal and fatal shutdown
share bounded cleanup of initialized runtime resources; subprocess acceptance
coverage verifies the process-boundary outcome.

`/health` is a liveness probe only: a 200 response means the ASGI app is
serving, not that runtime-fatal cleanup has completed.

## Media Jobs

Media cleanup and integrity jobs must be idempotent, reference-aware, and safe
against concurrent user activity.

The orphaned-media job is DB-driven: candidates are read from the persisted
asset `unreferenced_since` timestamp recorded by the delete-transaction
producer (see [Storage](storage.md)), never from a storage listing.
Each run samples the administrator's system media cleanup policy once, at run
start, before reading the first candidate page; each candidate page then
samples its target owners' settings and the database server clock
(`admission_now`) immediately before evaluating that page. A policy change
committed before a sample's start is visible to that sample. A policy change
committed after a sample's start does not retroactively cancel admissions
already computed from that sample, even if the corresponding claim
transaction has not yet committed; the next sample (the next run, or the next
page within the same run) picks up the change. The application process clock
is never the source of truth for eligibility; only the database server clock
is.

A run walks candidate pages by ascending asset id cursor until either its
claim batch fills or a full inventory pass completes. Pages containing only
`never` or not-yet-eligible candidates do not stop the walk, so later eligible
candidates within the same completed pass are not skipped. The job's poll
interval is a cadence between runs, not a deletion completion deadline:
reclaim time for any given asset depends on candidate volume and the claim
retry window, and there is no absolute wall-clock deadline enforced across job
timeouts, restarts, or failures. Operators observe scanned page/candidate
counts, claimed/deleted/retried/error counts, and whether the run completed a
full inventory pass, rather than a fixed time bound.

Claiming an asset is atomic: the repository re-validates persistent state,
unreferenced-since presence, and message-link absence under a row lock before
transitioning the asset to `DELETING`, in the same transaction as that
re-validation, closing a re-reference race window. Storage deletion happens
only after the claim transaction commits; the asset's DB row is deleted only
after its storage deletion succeeds. A storage failure, or a worker dying
mid-run, leaves the asset in `DELETING` with a claim timestamp; the scheduled
job reclaims and retries only its own stale `DELETING` claims (claimed longer
ago than the configured retry window), and never takes a `DELETING` row owned
by a different cleanup path (for example, expired-temporary-asset cleanup).
Configuration requires the claim retry window to exceed the job's own run
timeout, so a still-running claim is never mistaken for a stale one.

Message and session deletion call the same targeted claim/delete primitive as
an immediate post-commit fast path when the effective policy is `immediate`;
this is not a separate implementation, so a re-reference race is closed
identically whether cleanup runs from the fast path or the scheduled job.
Fast-path failures are silently recovered by the scheduled job's stale-claim
retry, so the fast path itself never blocks or fails the delete transaction it
follows.

Raw S3 orphan scanning (objects with no corresponding database asset) and
Admin Orphans remain a separate, manually-operated observability path; they
are not merged into or replaced by DB asset cleanup, which only ever acts on
assets that exist in the database.

User-account deletion remains outside this policy because the database cascade
deletes the account's media ownership graph as part of account removal.

## Admin Observability

`MaintenanceSettings` is exposed to administrators through
`SystemSettingsResponse.maintenance` as a read-only projection: the scheduler,
image transformer and password hasher offloads, and every cleanup/scan/lease
job. The response builder maps each field explicitly rather than serializing
the settings model, so a newly added `MaintenanceSettings` field is not
published automatically; publishing it requires an explicit addition to the
response schema, the builder mapping, and the reviewed field inventory that
keeps the two in sync.

Editability follows ownership, not the projection. Scheduler controls and the
worker-pool limits are deployment-owned: operators change them through
environment configuration, and the Admin API has no update path for them. The
per-job execution limits are database-owned `MaintenanceExecutionSettings`:
administrators edit them through the dedicated maintenance settings update
endpoint and its Admin page. The ownership split is defined in
[Configuration](../backend/architecture/configuration.md).

The Admin Media asset list similarly exposes a backend-computed
`cleanup_status` (`not_scheduled`, `waiting`, `blocked`, `eligible`,
`deleting`) plus `unreferenced_since`, `cleanup_eligible_at`, and
`cleanup_retry_at` per asset, derived the same way the orphaned-media job
itself evaluates eligibility (effective policy, `unreferenced_since`, and
database time). This projection is an operational display for administrators,
not the deletion source of truth: the scheduled job and the immediate
fast-path re-evaluate eligibility and re-validate state under a row lock at
claim time, independently of what the admin list last reported, so the
displayed status can be stale by the time an operator reads it and must never
be trusted as a precondition for a delete decision. The frontend renders this
value; it does not recompute cleanup policy or deadlines itself.
