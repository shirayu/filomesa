# Frontend / Architecture / Model Runtime

The app-wide model runtime owner coordinates model-control lifecycle and the
running-model status projection for authenticated users. Feature screens consume
that projection through `useRunningModels`; they do not own a second status
subscription.

The status endpoint's HTTP 204 means no active provider can deliver model
status. The frontend clears its last ready-model snapshot and pauses short
retries while it checks capability again periodically or after an existing
settings or visibility wakeup. A 200 response continues to deliver snapshots
through SSE. Normal stream completion and temporary request failures retain the
last snapshot and use the ordinary reconnect behavior; they do not mean that
status capability is absent.

Provider disposal aborts an active request and removes pending retries and
wakeups. Responses from a replaced request cannot update the current
projection.

## Shared connection

Browsers allow only about six HTTP/1.1 connections per host, so one long-lived
stream per tab would starve other requests once enough tabs are open. Where
`SharedWorker` is available, the origin as a whole holds exactly one status
stream: a shared worker owns the request, the reconnect and capability-probe
timers, and the latest frame, and relays each frame to every attached tab. Each
tab's `RunningModelsProvider` still owns everything after the frame arrives
(projection, startup anchors, ready toast, catalog refresh).

- A tab joining later receives the retained frame as a catalog-refresh
  obligation, mirroring the backend rule that a connection's first snapshot
  requires a catalog refetch. Existing tabs are not disturbed by a join.
- After HTTP 204 the retained frame is dropped and tabs that join while the
  capability probe is waiting also receive the empty projection. Transient
  disconnects keep the retained frame.
- Reported startup elapsed time is advanced by the worker's monotonic holding
  time when replayed; unreported models stay unreported.
- The last tab leaving aborts the request and discards the timers and the
  retained frame; a request that finishes afterwards is ignored.
- Wake requests (visibility, focus, settings change) are forwarded to the
  worker and coalesced there: requests arriving close together share one
  reconnect, but only while that request is still open: a request that already
  ended (for example in HTTP 204) never absorbs a later wake.
- A page that goes away (tab close, reload) releases its worker port on
  `pagehide` rather than relying on effect cleanup, and rejoins as a new tab if
  restored from the back/forward cache.
- Only a worker that cannot be created or fails to load before its first
  message degrades that tab to its own stream. A transient network failure of
  a running worker never degrades tabs; the worker retries, so recovery does not
  open one request per tab at once. The guarantee of one stream therefore
  covers the tabs that use the worker.

## Model startup status

The same stream also reports models that are starting. Ready and loading
snapshots are one projection owned by `RunningModelsProvider`: every valid frame
replaces both, and progress or message changes publish even when the ready IDs
are unchanged. A frame is validated as a whole against the generated stream
contract before any state or catalog effect; a malformed frame retains both
previous snapshots. Legacy frames (omitted `loading_models` or `running_models`)
mean empty snapshots, and a loading ID that is duplicated or also ready
invalidates the frame. Invalid optional progress degrades to unknown progress
and absent or non-string messages to no message, while the starting entry
itself is kept. The stream's EOF and transient failures retain both snapshots;
HTTP 204, disposal, and auth teardown clear them.

`paused_models` is part of the same projection: it lists local models whose upstream
inference is paused, and selectors show them as paused instead of running or stopped.
A frame omitting it means nothing is paused, and a later frame without the model
(resume, reconnect, unknown) clears it. The app does not offer pause or resume
controls.

Selectors consume the projection and never subscribe on their own. Progress is a
fraction shown as `Math.round(fraction * 100)` percent; unknown progress renders
no bar. The selected model shows its observed elapsed time directly below the
power switch while startup continues. The switch spinner still represents only
the load/unload API operation. The timer contains no startup spinner, label,
progress, or provider message; startup state and message changes remain available
to screen readers without announcing each numeric timer update. Dropdown rows
continue to show a compact spinner, label, and optional percentage without the
message. Starting, running, and stopped are distinguished by shape, text, and
accessible name. Chat waiting in the message list remains separate from model
startup status.

### Startup elapsed time and ready notification

The elapsed time is an observation, not the upstream load time: it counts from
the first loading frame this Provider saw (or the backend's `loading_elapsed_ms`
when present) and may be shorter than the real load if the model was already
starting when the stream connected. The startup timer shows only the duration;
the ready toast says "observed" to make this limit clear.
`RunningModelsProvider` keeps a client anchor (reported elapsed plus monotonic
receive time) per loading model outside the projection; wall-clock time is
never used. While loading continues, a smaller reported value (for
example after a reconnect) never rewinds the display, and a missing field
anchors at the first client observation. Anchors are dropped when a model leaves
loading, on HTTP 204, and on disposal.

The success toast is emitted from the frame handler, once, only when a model
with an anchor appears as ready. A model that is ready in the first frame, or
that disappears from loading without becoming ready, does not notify. The
toast follows `show_success_toasts`. The load API's success message only
acknowledges the request ("Starting model"); readiness is announced solely by
this stream transition.

## Models catalog refresh

The running-model status stream may also carry a catalog refresh signal. The
global stream owner (`RunningModelsProvider`) is the single place that turns a
valid signal into an invalidation of the shared models query; `useModels`
consumers only display the refetched catalog and keep their existing selection
preservation and deletion fallback. The signal is independent of the
running-model projection: it is honored even when the ready set is unchanged,
and a runtime-only update never starts model discovery by itself.

The wire payload is validated at runtime. Only a literal `true` requests a
refresh; a missing field (older backend) or a malformed field means no refresh.
Frames from a replaced, aborted, or disposed stream are ignored. A refresh
refetches the whole catalog, including the first frame after a reconnection;
the frontend does not infer which model field changed. When a refresh arrives
while the initial catalog fetch is still in flight, one follow-up refetch runs
after it settles so the query holds post-signal data. A failed refetch keeps the
previous catalog. Unobserved queries are only marked stale.

Only changes the backend can observe from model status are detected. Metadata or
other unobservable catalog changes keep the existing manual and ordinary query
refresh behavior.
