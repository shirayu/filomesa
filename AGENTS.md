# Development Instructions

## Principles

- Reply in the language the user writes in; this includes plan documents and review findings presented directly to the user (e.g. plan mode, code review output), unless the user specifies otherwise. Keep everything committed to the repository (docs, code, comments, commit messages, PR/issue text, identifiers) in English regardless of conversation language.
- Use `docs/README.md` as the canonical entry point for implementation rules, architecture decisions, contracts, and operational guidance.
- Prefer source-of-truth designs enforceable by normal code over rules that depend on lint, tests, or docs to be remembered.
- Preserve Clean Architecture boundaries. Domain code must not depend directly on infrastructure concerns.
- Prefer simple contract changes over compatibility aliases. Call out breaking or compatibility-impacting changes before implementing them, then update call sites and generated artifacts instead of preserving deprecated shapes without strong justification.
- Avoid duplicate frontend definitions. Define contracts in Python, expose them through API schemas or generated JSON artifacts, and consume generated TypeScript clients/types/constants in the frontend.
- When fixing a bug, write a regression test first when feasible, and prefer a root-cause fix over a symptom patch; close the gap structurally (lint, types, contracts) rather than relying on a comment or reviewer memory.
- When generalizing a review finding into a class-level fix, keep the fix inside the current task's owned contract. If fully closing the class needs a new mechanism outside that contract, file it as a separate follow-up task instead of building it inside the current one.
- Avoid self-validating checks. Contract, regression, generated-artifact, and acceptance-artifact checks must compare against an independently owned expectation, fixture, source of truth, or oracle. Recomputing the expected value with the same non-trivial logic that produced the value under test is only an invariant check; if that derivation is the source of truth, independently test its non-trivial branches.
- Tests must verify contract behavior and outcomes against independent expectations, using observable boundary results and controlled time. Follow [Test-Quality Gates](docs/cross-cutting/lint-strategy/test-quality.md) for detailed guidance.
- Follow `docs/cross-cutting/development.md` for boundary/contract review details.
- When writing or revising task plans, separate enforceable completion criteria from documented policy decisions and follow-up migrations.
- Source files allow ASCII plus emojis only. Treat filesystem paths as `Path` objects.
- Never commit credentials.

## Documentation Policy

- Write docs for intent, purpose, responsibilities, contracts, design rationale, stable behavior, and compatibility risks.
- Do not mirror implementation tables, file inventories, endpoint lists, or obvious code structure unless the list is itself a stable contract.
- Prefer ownership and boundary statements over step-by-step restatements of code.
- When a detail is enforced by lint, generated artifacts, or tests, document the policy and the owning check, not every current value.
- Keep examples minimal and contract-focused. Remove examples that only demonstrate syntax already clear from generated schemas or nearby code.
- Treat the documentation line-count warning as a review signal; split pages only at meaningful reader or responsibility boundaries, and do not remove stable contract content solely to fit the warning.
- If implementation and docs disagree, update the source of truth first, regenerate derived artifacts, then update docs to describe the stable contract.
- Keep `AGENTS.md` project-wide and mandatory. Put detailed guidance in `docs/`.

## Task Execution

- Before running host-side aggregate gates or container acceptance, read the linked operational prerequisites and verify the local interpreter, required services, and current image state. After a runtime-specific failure, search existing docs and task records for the same provider and error before changing runtime settings or retrying.
- For verbose aggregate tasks (`task`, `task -p`, `task lint`, `task test`, `task build`), use `task -o group --output-group-error-only <task_name>` so successful steps stay quiet and only failing commands print output. Judge success by the exit code.
- Do not use grouped quiet output for tasks whose stdout is the deliverable, such as `task tool:guide:lint:agent`, or for long-lived interactive tasks such as `task serve` and `task dev:*`.
- This grouped mode hides warnings from successful steps. Run the plain task when warnings are the object of investigation.

## Container Operations

- Before container work, read [Development Container](docs/cross-cutting/container/dev.md), [Production Container](docs/cross-cutting/container/prod.md), and the lifecycle instructions in `containers/dev/README.md`. Follow their host/runtime split instead of guessing which shell owns a command.
- Run repository tasks, Python checks, and aggregate gates inside the running development container. Enter it from the host with the matching Compose or Quadlet command in `containers/dev/README.md`; do not run `task dev:compose:exec` from inside the container because it needs the host's Docker or Podman CLI. Run stack lifecycle commands on the host through the documented `task dev:*` entrypoints.
- Build production images from the repository checkout with the host container engine and the revision-bearing command in `docs/cross-cutting/container/prod-build.md`. Before acceptance, inspect the active engine, required service state, and image freshness. Use disposable Compose projects and do not stop or remove containers or volumes that the current task did not create.
- A Podman error about a read-only `/run/user/<uid>/libpod` path inside a managed sandbox means host runtime access was denied; it does not prove Podman is absent or broken. Retry with approved host-engine access, or follow the temporary rootless API socket pattern in `.github/workflows/ci.yml` and verify its Unix socket with `/_ping` before setting `DOCKER_HOST`. Do not change persistent host Podman configuration to work around sandbox restrictions.
- Use a temporary `containers.conf` runtime override only when the failure specifically comes from `crun` accessing `/proc/self/oom_score_adj`; this does not fix Podman's earlier config or runroot initialization failures.
- If Compose-created containers on rootless Podman stay `unhealthy` and `podman exec` fails with `crun: write to /proc/self/oom_score_adj: Permission denied`, it is the known crun 1.31 and Podman `exec` incompatibility fixed in Podman 5.8.11 and 6.2.1; follow [Production Container](docs/cross-cutting/container/prod-podman-healthcheck.md) for the temporary runtime override and its `DOCKER_HOST` scope, and do not change persistent host Podman configuration or the Compose files.

## Key Lint Rules

- Guard asyncio.shield with asyncio.wait_for or document a reasoned exemption.
- Access repositories through UnitOfWorkInterface and let use cases own transaction boundaries.
- Domain and use-case code may depend on standard library, application code, and approved Pydantic validation packages only, plus the reviewed scoped exception for OpenAI SDK types in ChatParams.
- App.tsx owns exactly one CrossTabEventProvider composition; production subtrees cannot import, re-export, or dynamically import the Provider.
- No file under frontend/src may call createCrossTabEventService() at module scope under any name, except CrossTabEventProvider; feature code consumes the service through crossTabEventBus instead.
- Server-backed forms must use the shared draft synchronization hook instead of resetting a useForm draft in useEffect.
- Query hooks inside hidden Dialog, Sheet, or Popover content must be gated by open state, conditionally mounted, or explicitly exempted.
- App-global frontend lifecycle effects must be owned by a Provider, Manager, PageEffects, or Facade, or carry a reasoned exemption.
- Use the shared storage API and STORAGE_KEYS instead of direct storage access or raw keys, and route clipboard writes through the shared utility.
- Use Pydantic models at I/O boundaries instead of raw dict, TypedDict, NamedTuple, or dataclass payloads.
- Use SQLAlchemy expressions for production queries; direct SQL strings need a scoped technical exception.
- Check Python regex candidates against the reviewed baseline, exceptions, and migration ownership contract.
- Check TypeScript regex candidates against the reviewed baseline, generated contracts, and public workflow exceptions.
- Define closed string contracts as Python StrEnum and consume generated frontend types or constants.
- Check the CCW runtime policy shape, semantic-types policy separation, and stale boundary selectors.
- Check the generated required scenario TypeScript artifact keeps its public contract fields on branded and closed vocabulary types.
- Import generated contract types and runtime values instead of duplicating backend value sets in frontend code.
- Do not pass policy-covered IDs or byte sizes across boundaries as plain primitives.
- Keep scripts contract-critical fields on semantic field aliases or closed enums, not plain primitives.
- Provider streaming code needs per-read timeout behavior and stalled-stream contract coverage.
- Prefix lint entrypoints with check-, keep checker implementations in a reusable package rather than the entrypoint group, and never use the word linter.
- The reviewed soft-locator scenario inventory must stay closed: manifest rows must match their disposition evidence and the live soft-locator fall-through inventory must report nothing outside the manifest.
- The reviewed revision convergence scenario inventory must stay closed: manifest rows must connect their event, recovery, mutation, revision_source, and selector fields to their test consumer and production source.
- Reviewed E2E interactions must keep each selector connected to both its test consumer and its production source.

## Mandatory Contracts

- New domain repository Protocols must be registered on `UnitOfWorkInterface` or carry a reasoned `# lint: uow-exempt - <reason>` annotation.
- Use `AppException` with codes from `domain/errors/codes.py`, and keep generated `ErrorResponse` contracts in sync.
- CLI/lint scripts under `scripts/` must use `runCli`/`isCli` from `scripts/lib/lint-runner.ts`; `runCheck()` must be pure and only return issues.
- Admin and Settings page layout classes must stay behind `components/layout` templates, body primitives, and layout tokens.

## Quality Gates

- Run `task` after changes to set up the locked toolchain, generate artifacts, format, lint, test, and build.
- When changing generated contracts, run `task build:setup:generate` and fix resulting type, lint, and contract errors.
- Use targeted checks when relevant, for example `task lint:architecture:backend`, `task lint:contracts:error-codes`, or `task lint:contracts:workflow`.
- Testing expectations live in `docs/backend/testing.md`, `docs/frontend/testing.md`, and `docs/cross-cutting/test.e2e.md`.
- For host-side aggregate test service setup and test-only database/S3 variables, follow [Backend Testing](docs/backend/testing.md#aggregate-gate-outside-the-dev-container).
- If host-side Python checks find a stale `.venv-container` interpreter, follow [Development Container](docs/cross-cutting/container/dev.md#host-python-tooling) before rerunning the gate.
