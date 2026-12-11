# Frontend / Testing

Frontend tests protect user-visible behavior and generated contract usage. They
should not freeze incidental component structure.

## Coverage Responsibilities

- chat continuity: draft preservation, streaming state, edit/continue behavior,
  attachment lifecycle, scroll behavior, and terminal errors;
- workflow runtime: trigger selection, `when` behavior, step patches, UI
  interactions, and execution-history emission;
- auth and settings: refresh/recovery behavior, protected routes, and
  generated API contract handling;
- routing: URL parameter normalization, refresh recovery, session switching, and
  loop prevention;
- local storage: parse failure, logout clearing, and key ownership;
- guardrail lints: generated contract literals, lifecycle effect ownership, and
  hidden-query gating.

Chat scenario existence is a manifest contract, not an E2E cartesian product.
`config/lint/chat-scenario-coverage.json` lists the required stream-backed,
edit, continue, stop, multi-tab, and selected-model scenarios, their minimum
proof layers, and whether browser coverage is representative or not required.
Focused hook, reducer, facade, and component tests may own non-browser proof
layers, while representative browser rows must point at production E2E evidence.

## Test Style

Prefer user-level interactions and observable UI/state outcomes. Mock generated
clients and browser APIs at clear boundaries. Avoid asserting private hook order,
component nesting, or implementation-only helper calls unless the helper is the
public contract under test.

Mocks establish boundary inputs and collaboration, not the expected outcome.
Derive expectations from user-visible state or an independent fixture, rather
than echoing a mocked return value. For calls whose order is not a public
contract, assert the relevant arguments with `toHaveBeenCalledWith` (and an
appropriate matcher such as `objectContaining`) instead of reading
`mock.calls[N]`. This preserves the behavior contract while allowing unrelated
implementation sequencing to change.

Semantic test builders and typed fixtures own branded test values. A test
should not introduce an ordinary assertion merely to satisfy a local type
shape; move the construction to the builder or parse the value at the fixture
boundary. The live-source TypeScript cast policy owns the closed vocabulary
and rejects forbidden categories. Historical migration inventories are not a
live allowlist.

Repository-wide AST or TypeScript `Program` analysis is a static contract
concern, not a Vitest behavior-test concern. The owning custom contract check
must share its compiler state with the relevant lint entrypoint so frontend
coverage does not pay for a second repository-wide analysis.

## Parallel Isolation

Vitest files run in parallel, and `task -p` can add more concurrent frontend
load. A test that passes alone can still fail when the full runner is under
parallel scheduling pressure. These failures are especially hard to diagnose
when the symptom looks like a React timing issue: repeated single-file runs and
simple CPU-load loops may not exercise the same scheduling shape as `task -p`.

Integration tests should not import mutable service singletons directly unless
the singleton is the contract under test. When the service exposes a factory,
prefer a same-file `vi.mock` that returns a fresh file-local instance (for
example `createAuthRecoveryService()`) over a hand-rolled fake: the test stays
decoupled from process-local singleton state without duplicating the service's
semantics in the mock. Keeping shared singletons out of integration tests
narrows the test to the rendered route behavior and avoids coupling the
assertion to shared service state.
`scripts/lint/ts/tests/check-integration-test-async-boundaries.ts` enforces this
for auth recovery integration tests: importing `authRecoveryService` from an
`.integration.test.ts(x)` file requires a same-file module mock.

## Running Tests

Use Taskfile test tasks as the public interface. Discover exact task names with
`task -a`; use grouped quiet output for aggregate tasks as described in
`AGENTS.md`.

Vitest runs frontend tests in two projects. Files ending in `.node.test.ts` or
`.node.test.tsx` run in Node without the shared DOM setup; use these names for
tests that do not need browser APIs or the global test providers. Other
frontend `*.test.ts` and `*.test.tsx` files run in jsdom with the shared setup.
Keep a test in the jsdom project when it imports browser-dependent code or
relies on that setup. The normal frontend test and coverage tasks run both
projects.
