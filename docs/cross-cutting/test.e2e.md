# Cross-Cutting / Testing / E2E

End-to-end tests protect user-visible integration across backend, frontend,
storage, auth, and workflow behavior. They should cover journeys that unit tests
cannot validate meaningfully.

## Coverage Contract

E2E tests should focus on:

- authentication and protected-route recovery;
- chat send/stream/finalize behavior;
- deterministic provider behavior for repeatable assertions;
- user/admin resource ownership;
- media upload and cleanup-visible behavior;
- workflow UI and automation paths that require browser integration.
- representative multi-tab browser behavior where the same browser context has
  multiple pages sharing backend auth state and storage hints.

## Test Design

Use deterministic fixtures and providers. Avoid assertions tied to incidental
DOM structure when a user-visible role, label, or behavior assertion is
available.

E2E browser tests can opt in to fail-closed browser diagnostics with the
`e2e_browser_oracle` pytest marker. Marked tests fail on browser console
errors, uncaught page errors, and HTTP 500 responses even when the scenario's
visible assertions would otherwise pass. Streaming exceptions that occur after
an ASGI response has already started are owned by backend stream regressions,
because the browser may only observe the already started stream response.
Any Playwright page crash is a blocking failure for every E2E test, regardless
of the marker, because a renderer crash invalidates the browser evidence even
when the current page assertions happen to pass. E2E runs use regular Chromium
in new Headless mode.

The context diagnostic owner registers every page created in a fixture-owned
context, so additional tabs receive the same crash reporting as the primary
page. When `E2E_CPU_THROTTLE_RATE` is set, each page in that context receives
the configured Chromium CPU rate. Explicit scenario contexts must use the same
owner and close its CDP sessions during teardown. Console, uncaught page error,
and HTTP 500 failures remain opt-in through `e2e_browser_oracle`; scenario SSE
abort and fulfill routes remain owned by their scenarios.

Failure diagnostics are repository-owned. Each E2E runner invocation gives the
pytest hook and no-progress watchdog the same absolute run directory under
`artifacts/e2e/failures/<local-YYYY-MM-DDTHH-MM-SS>.<8-hex-suffix>/`; the
directory is created only when a diagnostic is written. The suffix is derived
from per-run entropy so invocations started within the same local second remain
distinct. The timestamp uses the E2E process's configured local time zone so
failure directories match the environment in which the run was started.
Failure files include worker, phase, test identity, and a node digest so
parallel phases do not overwrite one another. A fully successful run removes
its empty run directory, while failure and cancellation artifacts remain
available for investigation. Under pytest-xdist, the shared failure hook writes
bounded text diagnostics only; it does not collect Playwright screenshots or
HTML snapshots because those heavy artifacts can hide the original assertion
failure during parallel teardown. Pytest-timeout failures also stop after
writing text diagnostics, including local non-xdist runs. Local non-xdist
failures without a pytest timeout may collect screenshot and HTML artifacts.
Page URLs in text diagnostics have their userinfo, query, and fragment removed.
Other diagnostic text is bounded but is
not a generic secret-redaction contract: E2E runs must use synthetic
credentials and must never receive production credentials or real user data.

## Long-Chat Memory Audit

The long-chat memory audit is a developer-only diagnostic workflow, not part of
the default correctness suite. `task test:e2e:memory-audit` must be invoked
explicitly; the `memory_audit` scenario is excluded from the aggregate E2E run.
Its page-side payload metrics are enabled only by the `memory-audit=1` query
parameter. Native CDP sampling and the User Timing clearing control are also
opt-in through their respective `MEMORY_AUDIT_*` environment variables.

The page-side diagnostic branch is compiled into the frontend because it
observes chat state at its owner boundary, but it is dormant on normal
production URLs and does not change normal chat behavior. Heap snapshots and
native profiles are local diagnostic artifacts and must not be committed because
they can contain conversation content. Memory audit evidence separates JS heap,
chat payload, renderer RSS, and other Chromium processes; a high RSS value alone
is not a leak classification.

## Existence and Authorization Oracles

E2E existence checks must use the fail-closed helpers in
`tests/e2e/locators.py` (`expect_any_attached` / `expect_any_visible`).
They union candidate locators with Playwright's `or_()` combinator and
assert through the auto-waiting assertion contract: no match fails the
test, and a late match within the timeout still passes. Candidate
locators must be stable selectors registered by production components
(`data-testid` based); translated text, partial matches, and broad CSS
selectors are not acceptable candidates. Per-test
`for loc in [...]: if loc.count() > 0: return` searches are never a
substitute, because they pass implicitly when nothing matches.

Authorization semantics and negative oracles — denial redirects, error
surfaces, and negative authentication-state assertions — are owned by
authorization negative-oracle tests, not by the existence helpers.
Handoff rows keep a reasoned `# lint: allow-soft-locator - <reason>`
exemption until that owner replaces them with a negative
production-path oracle.

The reviewed soft-locator scenario inventory is a closed contract owned
by `config/lint/e2e-existence-scenarios.json`.
`lint:tests:e2e-existence-scenarios` verifies that every inventory row
matches its disposition evidence (migrated, deleted, or security
handoff) and that the live soft-locator fall-through inventory — owned
by blocking `lint:tests:e2e-soft-locator` — reports nothing outside the
manifest. A new existence scenario must
register its row in the manifest; a fall-through that reappears without
a manifest row fails the closure check.

Reviewed interaction scenarios additionally use
`config/lint/e2e-selector-contract-scenarios.json`. Each selector binding pins
its production source and is checked against both that source and the E2E
consumer; each scenario also records browser evidence and the observable
post-action outcome. The manifest also declares source fragments for the
browser evidence and outcome, so the checker verifies that the recorded
evidence is present in the reviewed test function. Selector or outcome-only
checks are not an interaction oracle. A scenario joins this manifest once its
reviewed test function drives production browser evidence; scenarios still
owned by a manifest/oracle contract task without browser execution stay on
their own acceptance-contract manifest until a later task adds the browser
proof.

Revision convergence acceptance owns an independent manifest,
`tests/e2e/fixtures/multi_tab_revision_convergence_scenarios.json`, checked by
`lint:tests:e2e-revision-convergence-scenarios`. Each row pins the closed
`event`/`recovery`/`mutation`/`revision_source` vocabulary, the expected outcome fields, and
selector/production-source bindings; the checker proves every field is consumed by that row's own
scoped assertions in the reviewed test consumer, so a mutation on one row cannot be masked by
another row asserting the same literal. This manifest is the closed acceptance-contract source of
truth for the five rows, independent from the selector-contract manifest above.
Revision-convergence scenarios use a per-scenario resource owner. Provider registration ownership
begins after POST or PUT succeeds, before smoke verification; registration deletion, mock-server
stop, browser/page close, and request-barrier cleanup are independent actions, and a failed route
continuation must not prevent later cleanup. Teardown deletes with the revision fetched
immediately before the delete, not the setup-time revision, since mutating rows (send-message,
title-update) advance it after setup. The revision-convergence scenario manifest and its live
scenario checker owns the closed resource inventory; diagnostic and no-effect assertion semantics are
separate downstream responsibilities.
No-effect assertions run the action, then an independent observer checks persisted requests; only
successful action plus zero requests is no-effect, while action exceptions including timeouts
fail. Artifacts retain scenario, setup/body/teardown phase, row outcome, provider/barrier/
held-route state, and a ledger (keyed off each item's real node id) distinguishing
failed, xfailed, and not-executed identities; passing rows are not recorded as failures.

## Operations

The root deployment acceptance is an explicit real-stack check, separate from
the normal shared-backend E2E suite. Run
`bash tests/e2e/run_compose_acceptance.sh` from the repository root to create
a randomized Compose project, complete setup and a real admin login in
Chromium, verify the setup-to-app handoff keeps the database and storage
containers, verify `/ready`, verify setup is no longer exposed, scan inspect/log
evidence for secret values, exercise a second project and a retained
pre-existing volume, restart the normal application, remove the deployment
state volume to verify fail-closed startup, and run the retained-database
failure matrix. Set `COMPOSE_ACCEPTANCE_PORT` and
`COMPOSE_ACCEPTANCE_PARALLEL_PORT` when local services own the default ports.
The script must not be used against a production project.

Run E2E through Taskfile targets so ports, services, build artifacts, and test
environment variables stay aligned with the repository contract.
The runner's health preflight is the sole server-readiness gate: a server that
cannot start or become ready fails the E2E task before pytest begins. E2E
pytest configuration must not convert this execution failure into a suite-wide
skip.
Runner and Compose HTTP probes use one elapsed-time budget per readiness wait;
each request is capped by the remaining budget and has connection and total
transfer deadlines. The S3 preflight only checks for an HTTP response and does
not claim bucket authorization or object access.
The Taskfile E2E runner wraps pytest in a no-progress watchdog. If pytest stops
emitting output for the configured interval, the watchdog terminates the pytest
process group, exits non-zero, and prints a diagnostic containing the pytest
output tail, E2E server log tail, recorded server process attributes
(pid/ppid/pgid/stat/cpu/etime), and worker process snapshot. Any other pytest
failure also prints only the last 120 lines of the E2E server log, keeping
request-heavy access logs from flooding the terminal. The default
interval is owned by `tests/e2e/watchdog.py`; operators may override it with
`E2E_NO_PROGRESS_TIMEOUT_SECONDS` for local investigation without changing the
repository contract. Other non-zero exits get a server-vs-assertion classification
from the E2E server log, printed after the log tail without changing the exit status
([Backend Testing](../backend/testing.md)).
During a watchdog timeout, each xdist worker's latest E2E node and phase are read
from an atomic heartbeat file, and the watchdog requests a bounded `faulthandler`
stack dump with SIGUSR2 before termination. These sections identify the stalled
test and distinguish a pytest/browser wait from an application-side problem
without reproducing the hang. Full runs emit operations metadata bound to the
JUnit artifact and validate normal `loadfile` topology ([Backend Testing](../backend/testing.md)).
Use `task test:e2e:ci-like` to investigate timing-sensitive Chromium
behavior locally. This task applies a Chromium CPU throttle and a reduced pytest
worker count (both owned by `taskfiles/Taskfile.test.yml`), approximating the CI schedule while leaving the
normal E2E task unchanged. A failure in this mode is evidence of timing
sensitivity, not proof that the local machine exactly matches CI.

CI runs the normal phase, controlled model-selection phase, and controlled
chat-history worker-isolation phase through `test:e2e:ci`. The two history
participants use separate xdist workers and record each worker ID in JUnit.
After the E2E task, CI retains phase JUnit XML, operations JSON, and bounded
text failure diagnostics for one day, including when the task fails. Missing
files are reported as a warning so an E2E startup failure remains the primary
job failure.

The E2E application server lifecycle is owned by the Taskfile E2E runner, not by
the watchdog — the watchdog detects pytest no-progress and stops only the pytest
process group (on no-progress and on its own cancellation, forwarding
TERM/INT/HUP because pytest runs in its own session). The Taskfile delegates the
run to `tests/e2e/run_e2e.sh` — real bash, because the task runner's inline
shell cannot register signal traps — which starts the server through
`tests/e2e/server_launcher.py`. The launcher keeps the server subordinate to the
task shell: the server receives SIGTERM when the launcher exits for any reason
(Linux parent-death signal, with a parent-pid poll backstop where that is
unavailable), so a task shell killed without running its traps (e.g. SIGKILL)
cannot orphan the server. Normal exit and INT/TERM/HUP cancellation run the
idempotent cleanup in the runner, whose stop side lives in
`tests/e2e/e2e_cleanup.sh`: SIGTERM to the recorded server pid, SIGKILL after a
grace period, followed by the test database and runtime-login teardown. Cleanup
treats an already-exited pid as success but surfaces processes it cannot kill
and database teardown failures instead of hiding them, without overriding a
non-zero pytest status.
The E2E database setup path uses `FILOMESA_E2E_DATABASE_URL` when set,
otherwise `FILOMESA_DATABASE_PROVISIONING_URL`, and finally the local default.
It does not use `FILOMESA_DATABASE_URL` for database creation, migrations, or
runtime-login provisioning because that variable is the server's runtime-only
URL.

Multi-tab E2E coverage should stay representative. Use one browser context with
multiple pages for user-visible auth convergence, chat invalidation, active
session deletion, and revision-conflict behavior. Keep transport-loss,
stream-terminal classification, refresh-lock fallback, and mutation-pipeline
permutations in targeted frontend/backend tests unless browser integration is
needed for the assertion.

The normal auth suite keeps API login helpers for fast setup and includes a
worker-isolated browser form submission that waits for the login response and
an authenticated control. Invalid credentials require both the rejected
response and the visible error surface; empty form validation must prevent the
request. The basic New Chat journey starts from a saved conversation and checks
that its message is no longer shown after navigation. The logout-button smoke
only proves that the control is available; the multi-tab convergence scenario
owns proof that the production logout action works.

When a multi-page scenario must prove that a request barrier is holding a route,
observe the route handler's held-route state after the browser action. Do not
nest a synchronous request-event waiter on one page around an action whose
response waiter runs on another page; both waiters share Playwright's synchronous
dispatcher. Browser-side animation-frame conditions used by interaction helpers
must have a local deadline and fail with the unmet condition when the target
detaches or never becomes ready.

Representative multi-tab E2E must exercise the production frontend action that
publishes the runtime hint. Synthetic `BroadcastChannel` or storage event
injection belongs in targeted transport/subscriber tests and does not count as a
representative browser-level convergence check.

Remote presentation acceptance is represented by the two-page scenario in
`tests/e2e/multi_tab/test_multi_tab_remote_presentation.py`. Its independent
scenario fixture covers both the following-at-bottom immediate apply path and
the reading-position pending path; focused frontend tests remain responsible for
the full safety-gate matrix and apply failure branches.

The auth refresh rotation race is owned by the representative two-page scenario
in `tests/e2e/multi_tab/test_multi_tab_auth_refresh.py`. A Playwright request
barrier holds the losing tab's production refresh request, orders the competing tab's rotation first,
and releases the held request with the backend's stale-token 401 shape; the
post-conflict convergence (real `/me` verification, authenticated convergence,
and the final auth-required surface) is asserted against the real backend. The
request barrier is the owned ordering mechanism for auth refresh E2E: no TTL
shortening, test clocks, real-time expiry, or fixed sleeps may trigger or order
the scenarios. Refresh-lock fallback branch coverage stays in targeted
frontend tests.

Chat scenario coverage is owned by a manifest-driven test-quality check. The
manifest records the required proof layers for stream-backed and branch-visible
chat scenarios, including whether browser coverage is representative or not
required for that row. A representative E2E row must point at production browser
evidence; focused hook, reducer, or component tests may satisfy non-browser
proof layers but do not count as production UI proof unless the manifest marks
them as production component evidence. `lint:tests:chat-scenario-coverage`
checks the required scenario inventory, manifest shape, E2E policy, and evidence
existence. General assertion-quality and E2E soft-locator checks own the
structural quality of test artifacts that already exist; chat scenario coverage
owns whether the required chat scenario rows and minimum proof layers exist at
all.

All xdist workers share one backend process, so any state scoped to a shared
account (e.g. a user-runtime setting) is a cross-worker race under parallel
execution, even though each worker's provider registration is already
per-worker isolated. Tests that combine a per-worker provider with
account-scoped state must authenticate as a per-worker user rather than the
shared default test user.
