# browser-check

`browser-check` is an agent-facing development workflow for checking the
browser application without making an external LLM part of the default test
oracle. Its default fake run starts a private fake OpenAI-compatible upstream,
creates a temporary run user, starts a non-reload backend and Vite frontend,
executes a JSONL Playwright script, and retains non-secret artifacts in a
run-specific directory. It does not require the persistent manual UI check
user.

The Python models in `.agents/skills/browser-check/contract.py` are the
runtime source of truth for JSONL commands, upstream modes, fake scenarios, and
run-user roles. The driver validates the complete script before starting a
browser. Screenshots are confined to the script's run directory; blank lines
are allowed, while the legacy whitespace-separated text format is not. The
driver exit code reflects both script completion and any browser console or
page error reported during the run, so a nonzero exit is sufficient to treat a
check as failed without separately auditing `driver.log`.

Every command except `eval` is a closed, pre-validated operation. `eval` is a
deliberate, narrow exception: it runs an agent-authored script as a
`page.evaluate` function body and prints the result to `driver.log` for human
inspection only. Its result is never compared or used for pass/fail, so it
carries no assertion semantics and needs no independent oracle. Use it only
for one-off diagnostics (e.g. cross-element layout geometry) that no existing
op covers; reach for a dedicated op instead when a check needs a fixed,
repeatable operation.

Fake startup uses the existing `openai_compatible` adapter with a `/v1` base
URL. It registers one in-memory provider and explicitly disables LiteLLM
catalog eligibility. It does not load persisted provider rows or persisted
catalog state, and does not modify the provider table or global default. The
fake upstream exposes readiness, a fixed model list, deterministic chat SSE
and JSON responses, in-memory model load/state/unload endpoints, bounded first-token delay,
deterministic mid-stream failure, malformed model-list response, and Markdown external image scenarios.
The `decision` scenario adds a decision-only model (advertised through the provider `architecture`
`decisions` output modality, so no application-side special case) and a deterministic `/v1/systemone`
route for checking the chat Decision action. Decision content is not chat context, so a check proves that
a Decision run and its automatic title produce no chat-completion request: the fake upstream records inference
requests in arrival order (`/received`) and logs one `INFERENCE` line per request to the retained `fake.log`, and the saved title is read back through the session API.
The checked-in `decision-reuse-edit.jsonl` scenario also fills fixed state,
question, and option values, reloads the page with that draft still unsaved,
then fills and runs the request, reopens its input card, edits the state, and
runs it again. The retained fake log provides an independent count of two
System One requests; focused frontend cases own the literal request and
active-tail parent expectations.
`real` is an explicit mode for integration
checks; there is no `none` mode. Real mode requires an explicit
`--credentials` path and never creates the fixed user implicitly. When a real
or manual UI check needs persistent credentials, create or reuse
`manual-ui-check-user` with the dev-container task and pass
`/home/appuser/.local/state/filomesa/manual-ui-check-user.json` explicitly.

Fake startup is a dev-only server composition. The launcher supplies
`FILOMESA_BROWSER_CHECK_ALLOW=1`, the server requires `NODE_ENV=development`,
rejects reload mode, and accepts only a loopback HTTP `/v1` endpoint. Port
allocation is best effort: a bind race that remains after the retry budget is
exhausted is a clear run failure and never a reason to terminate a foreign
process. The launcher retries confirmed bind conflicts within a bounded budget set by
`--port-retries` (`0` disables retries; the default and upper bound are owned by
`.agents/skills/browser-check/launcher.py`). Other
startup failures are not retried. Every launcher-owned process is kept in its
own process group and receives parent-death supervision.

Run users use a dedicated producer and default to the `USER` role. The producer
is the only path allowed to create the reserved `browser-check-` username
prefix, and assigns the bounded browser-check lifetime from the database server
clock; its duration is owned by `filomesa/usecase/user/create_browser_check.py`. An
admin role is opt-in for admin UI checks. The normal launcher cleanup uses a
different active admin actor, removes the secret path regardless of the
outcome, and records cleanup results in the non-secret receipt. Database
deletion occurs before storage-prefix cleanup; a storage failure is recorded
as `db_deleted/storage_pending` and can be retried without repeating database
deletion. Persistent manual UI check users are outside this workflow's cleanup
ownership. The scheduled expired-user maintenance job is the abnormal-recovery
path: it deletes the storage prefix first and retains the database row when
either side fails, so the next run can retry. Its guarantee requires both the
global maintenance switch and the dedicated job setting to be enabled.

Retry a receipt only after inspecting its retained logs and confirming that its
database cleanup is complete:

```bash
uv run python .agents/skills/browser-check/launcher.py \
  --retry-receipt /tmp/browser-check-<run-id>/run.json
```

The retry accepts only a receipt in `db_deleted/storage_pending` state and
updates the same receipt after the user prefix is removed. It does not create
credentials or repeat database deletion.

The launcher retains the script, process logs, driver output, screenshots, and
run receipt after normal completion or a catchable failure. SIGKILL or
container loss may leave a run user behind; the scheduled expired-user
maintenance job described above is its recovery path.

When a scripted step raises (a `wait_for` timeout, a missing element, or any
other driver exception), the driver captures one failure artifact triplet
under `<run directory>/artifacts/failure-<local-timestamp>.<8-hex-suffix>.*`:
a viewport screenshot (`.png`), the page HTML (`.html`), and a text summary
(`.txt`) with the sanitized page URL (query and fragment stripped) and the
exception representation, unbounded in length since it is not truncated. The
artifact directory is separate from script-requested screenshots (which use
whatever relative name the script supplies) so the two never collide. This
mirrors the failure diagnostic shape used by `artifacts/e2e/failures/` (see
[E2E Tests](test.e2e.md)) without that suite's per-worker/per-phase
fan-out, which does not apply to this tool's single-run, single-page design.
If the page or context has already crashed or closed by the time the
exception is caught, diagnostic capture is best-effort: capture failures are
logged to stderr and the original exception still propagates, but no
artifact triplet is written for that run.
