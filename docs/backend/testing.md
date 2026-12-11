# Backend / Testing

Backend tests protect contracts and behavior across the Clean Architecture
boundary. They should verify use-case behavior and adapter contracts rather than
snapshotting implementation details.

## Test Ownership

- Domain tests cover invariants, value-object validation, semantic types, and
  error-code behavior.
- Use-case tests cover authorization, transaction ownership, repository
  coordination, expected failures, and commit/rollback semantics.
- Infrastructure tests cover adapter mapping, database persistence, migrations,
  provider behavior, storage behavior, and cleanup.
- Presentation tests cover request parsing, auth dependencies, response shape,
  HTTP/SSE error conversion, and generated schema compatibility.

## Required Coverage Themes

- `AppException` and error-code mapping for expected failures.
- Unit-of-work access and commit ownership.
- Provider streaming stalled-read behavior and terminal errors.
- Cancellation-safe persistence for streaming paths.
- Workflow contract validation and execution-history persistence.
- Media upload, reference-state, cleanup, and storage failure recovery.
- Settings composition and database-owned runtime policy.
- Backend DB persistence scenarios that depend on foreign-key actions, cascade
  ordering, check constraints, autoflush timing, or durable runtime state shape
  are owned by integration evidence and the backend persistence scenario
  manifest. `lint:tests:backend-persistence-scenarios` checks that each listed
  scenario has an owning test file, test function, case id, proof layer, and
  reason; line coverage alone is not accepted as proof for these contracts.
- Every persisted mutation policy entry (`PersistedMutationId`) needs at least
  one success-path test that exercises its executor through
  `require_execution_context`. That runtime check already rejects any
  disagreement between mutation ID, caller kind, persisted step kind, evidence
  source, and stream kind; an entry with no test is the only way a wrong
  combination can reach production undetected, so coverage—not a static
  analyzer reconstructing Python's binding rules—closes that gap.

## Test Style

Prefer focused fixtures and explicit fake repositories/services over broad
mocking of internals. Tests should name the contract being protected. When a
test only repeats the current implementation structure, replace it with a
contract-level assertion or delete it.

An oracle must be independent from the behavior under test. A mock can prove a
collaboration boundary, but an assertion derived from that mock's configured
return value only echoes the implementation. Query predicates, including
`WHERE` filtering, are persistence contracts: prove them with integration data
whose expected result differs when the predicate is absent or wrong, rather
than with a repository mock.

Test public behavior before reaching into private members. Direct private
access is appropriate only when an adapter boundary itself is the contract and
the public surface cannot express that contract; record that decision with the
test. Likewise, use argument-based call assertions unless call order is an
explicit contract. Positional mock-call inspection couples a test to incidental
implementation sequencing.

Control time through observable state transitions, clocks, events, barriers, or
fake waits. A test that needs elapsed wall-clock time belongs to the owning
performance measurement path; it must not turn an environmental timing
threshold into a correctness assertion.

Shared test builders, fakes, stubs, and `conftest.py` fixtures are boundary
infrastructure. When they accept or return policy-covered IDs, revisions, byte
sizes, durations, or token counts, keep the same semantic types used by the
domain-facing contract. Local values inside individual test cases may remain raw
wire or fixture data until they enter such a boundary.

Python semantic test values belong in the reviewed factory/builder owner, and
Protocol doubles belong in typed stubs or fakes. Do not add a test-only
`typing.cast()` to bypass that ownership. The live-source Python cast policy is
the blocking forbidden-row gate and closed vocabulary for these sites.

## Running Tests

Use the Taskfile as the public test interface. Discover current task names with
`task -a`; use quiet grouped output for aggregate test tasks as described in
`AGENTS.md`.

`task test:backend` is the blocking correctness suite. `task tool:report:performance`
serially reruns the DI invariant tests with duration reporting, but its
measurement result is report-only; the same invariants remain blocking in the
correctness suite. Use it for local measurements; a stable benchmark environment
and comparison policy are required before making performance a blocking gate.

Integration and E2E database bootstrap use provisioning-capable credentials.
`FILOMESA_TEST_DATABASE_URL`, `FILOMESA_E2E_DATABASE_URL`, and
`FILOMESA_SUBPROCESS_E2E_DATABASE_URL` are test-specific overrides; otherwise
the bootstrap falls back to `FILOMESA_DATABASE_PROVISIONING_URL`. It must not
fall back to `FILOMESA_DATABASE_URL`, which is reserved for the runtime server
login.

### Aggregate Gate Outside the Dev Container

The development container supplies the database and S3 services on its Compose
network. When running the aggregate gate from the host, provide all three
database URL overrides above and point them at a disposable PostgreSQL server
where the supplied login can create and drop databases and roles. The test
fixtures create and remove per-run databases; do not point them at a retained,
shared, or production database.

The storage integration and subprocess suites use the allowlisted
`FILOMESA_STORAGE_TEST_*` variables for their endpoint and test credentials.
Point them at a reachable test S3 service whose identity has those credentials.
The browser E2E runner starts the application as a host process and reads
`FILOMESA_STORAGE__ENDPOINT_URL` directly; a Compose-only hostname such as
`seaweedfs-s3` is reachable only when the runner shares that Compose network.
The subprocess and E2E startup paths use the `filomesa-media` bucket, so
provision it in a disposable S3 service before those suites run. Never reuse
production storage credentials.

`TEST_MAX_WORKERS` can cap suite concurrency while keeping the configured
worker layout explicit. If a suite fails before collecting tests or during
fixture setup, check its required database and storage endpoints first; those
failures do not establish an application regression.

### Test Process Environment Isolation

Python test entrypoints (`task test:backend`, `task test:scripts-python`,
`task test:subprocess`, `task tool:report:performance`, and a direct
`uv run pytest` invocation) do not inherit host- or dev-container-provided
`FILOMESA_` application configuration. `tests/env_isolation.py` owns the
allow/deny policy: every `FILOMESA_` variable is stripped before test
collection begins except a small allowlist of test-infrastructure inputs
(test database provisioning URLs, and the `FILOMESA_STORAGE_TEST_*` overrides
the SeaweedFS storage integration tests use — deliberately distinct names from
the app-config `FILOMESA_STORAGE__*` settings). `tests/conftest.py`'s
`pytest_configure` hook enforces this for any pytest invocation, and
`taskfiles/Taskfile.test.yml`'s `PYTEST_ENV_PREFIX` (`tests.env_isolation_exec`)
enforces it at the OS process boundary so even module-level test code that
runs before any fixture never observes host state.

A test that needs a `FILOMESA_` app-config value sets it itself with
`monkeypatch.setenv`/`monkeypatch.delenv` (see `tests/conftest.py`'s
`required_runtime_environment` fixture for the default storage/auth baseline).
A genuinely new test-infrastructure input (not app config) is added to
`ALLOWED_TEST_INFRASTRUCTURE_ENV_VARS` in `tests/env_isolation.py`, following
the existing test-specific-override naming convention rather than reusing an
app-config variable name.

The one intentional exception is `tests/subprocess_e2e/server_process.py`'s
`_PRISTINE_ENVIRON` snapshot, which launches a real `server start` subprocess
and relies on `env.setdefault(...)` fallbacks for any app-config value the
isolated test process no longer carries.

## Full E2E Operations Receipt

`task test:e2e` writes a run-level JUnit artifact (`coverage/e2e/junit.xml`).
`task test:e2e:operations-receipt` (backed by
`scripts/packages/test_quality/full_e2e_operations_receipt.py`)
validates that artifact's run-level shape: the run collected at least one
node (an empty run is rejected, not treated as trivially complete), used the
exact `tests/e2e/` root with the normal `--dist=loadfile` worker topology, and
has a collection inventory that matches the JUnit terminal inventory. The
operations metadata records the execution mode and a digest of the JUnit
artifact so the receipt cannot combine artifacts from different runs. The
controlled model-selection and controlled chat-history worker-isolation
participants are excluded from the normal marker expression and run as
separate controlled phases after the normal phase of `task test:e2e` (and its
CI variant). Each controlled phase supplies its own explicit two-worker
topology (`--dist=load` for model selection, `--dist=loadfile` for chat
history) and writes separate run-level artifacts, so it cannot overwrite the
normal receipt. Participant coordination files are written only below pytest's
temporary directory and are removed with the test run; no workspace-level
model-selection result directory is part of the contract. It does not evaluate
per-test correctness or compare against a baseline; it owns only run-level
validity.
`tests/e2e/run_e2e.sh` validates the full-run receipt after pytest completes and
also classifies any non-timeout pytest failure as a server runtime failure or an
assertion failure by checking the E2E server log for an unhandled exception
traceback, printed alongside the server log tail without changing the runner's
own exit status.
