# Stop And Stream Process

Stopping a stream is a durable backend operation. It is not equivalent to
closing a fetch request, aborting a browser reader, or losing the process that
won the provider claim.

## Stream Process Ownership

The claim winner owns one request-scoped process. It prepares a public control
frame, yields that frame, starts provider work inside cleanup ownership, renews
its lease through independently transacted heartbeat ticks, and eventually
terminalizes or yields recovery authority.

The stream process samples ready signals in a closed priority order: commit
proof, lease loss, terminal database failure, durable stop, client departure,
provider terminal, then provider chunk. It consumes one winner at a time.
Process-local events may improve latency, but they do not create durable truth
without the action fence and write epoch checks.

The heartbeat is independently transacted: it never reuses or retains the request
unit of work, and every renewal and stop observation opens a fresh unit of work
from the durable runtime capability.

Cleanup is deadline-bounded and joins after re-cancellation. Secondary cleanup failure, timeout, or repeated
cancellation does not overwrite the primary terminal result. If provider,
heartbeat, registry, or cleanup-task resources cannot reach zero by the
deadline, the process reports one runtime-resource fatal identity to the
runtime supervisor exactly once through `RuntimeResourceSupervisorInterface`
and cannot continue serving as ready. The recovery supervisor owns the resulting
unready state and fatal exit.

## Cross-Instance Stop

The control frame exposes the public action identity, request correlation,
assistant identity, and action kind. It never exposes the action fence or write
epoch token. A stop request must include the action identity and must match the
authenticated owner, session, path assistant, runtime version, and action state
before persisting `stop-requested`.

Persisting stop intent precedes any process-local registry signal. Once the
intent commits, caller cancellation or response loss cannot erase it. Another
instance, a restarted worker, or mandatory recovery observes the same database
state and converges on the same settlement path.

The stop endpoint waits only for a bounded request deadline. It returns a
terminal settlement after durable proof, terminal session deletion after an
owner-scoped delete that happens after the stop request, or a typed pending
result with backend retry timing. The pending retry delay is a non-negative
millisecond ceiling computed from the response-time database clock, so clients
cannot schedule before the stored deadline by truncating fractional milliseconds. Initial absence remains not-found and is not
collapsed into terminal deletion.

## Frontend Contract

Frontend stop state remains separate from transport loading state. Send stays
blocked while a stop request is outstanding, even if local fetch has closed.
A failed stop keeps the original target pinned so retry addresses the same
durable action.

Pending is not completion. It preserves the durable stop intent and leaves
later persisted mutations blocked until runtime-history reconciliation returns
a settled snapshot or a terminal handoff. The backend's
`minimum_retry_after_ms` is already computed against database time; clients use
it as received and do not recompute the deadline from browser wall clock.

See [Streaming](../../frontend/architecture/chat/streaming.md) for the
tab-local UI contract and [Repository And Unit Of Work](../../backend/architecture/repository_persistence.md)
for the protected mutation boundary.
