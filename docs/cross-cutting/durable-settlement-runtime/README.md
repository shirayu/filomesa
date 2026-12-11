# Durable Settlement Runtime

Durable settlement runtime docs describe how persisted chat actions become
stable backend truth across tabs, streams, process recovery, and runtime
cutover. This directory is the permanent owner-docs entry point for that
contract.

## Reading Order

| Area | Owner Document |
| --- | --- |
| Final owner map, compatibility boundary, and source-of-truth policy | [`ownership.md`](ownership.md) |
| Settled and unsettled runtime history, probes, and portable document separation | [`runtime-history.md`](runtime-history.md) |
| Frontend reconciliation facade, apply acknowledgment, and mutation-gate handoff | [`frontend-reconciliation.md`](frontend-reconciliation.md) |
| Durable action admission, lifecycle, settlement, and provider authority | [`durable-actions.md`](durable-actions.md) |
| Cross-instance Stop, stream process priority, heartbeat, and cleanup | [`stop-and-stream-process.md`](stop-and-stream-process.md) |
| Public route version fence and upgrade-required handoff | [`runtime-contract-version.md`](runtime-contract-version.md) |
| Protected runtime write epoch, token secrecy, and role separation | [`runtime-write-epoch.md`](runtime-write-epoch.md) |
| Ordered production cutover, preflight freshness, and forward fix | [`runtime-cutover.md`](runtime-cutover.md) |

The detailed pages are intentionally split by runtime responsibility and reader
need. Long tables of endpoints, oracle rows, cutover states, and split execution
ownership do not belong in this directory. The repository line-count check is a
secondary review signal and must not replace meaningful ownership boundaries.

## Source-Of-Truth Policy

The runtime semantic contract, generated API artifacts, semantic fixtures, and
owning checks define the exhaustive machine-readable shape. Docs describe the
stable responsibilities, compatibility risks, and why each boundary exists.

Do not copy implementation inventories, fixture row tables, generated schema
field lists, task IDs, or historical unresolved notes into these pages. Link to
the owning generated artifact or check when exhaustive current values matter.

The durable settlement runtime docs are separate from the multi-tab guide. The
guide teaches the browser and UI convergence model; this directory owns the
durable backend and frontend-apply runtime contract.
