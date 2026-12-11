# Task System

The Taskfile is the public automation interface for development, linting,
testing, generation, and build checks. Prefer tasks over invoking underlying
tools directly when the task exists.

## Design Contract

- aggregate tasks compose smaller checks and should be safe to run repeatedly;
- lint/test/build tasks are the quality gate, not documentation inventories;
- task names should describe the contract being checked;
- generated artifacts are refreshed through build/setup generation tasks before
  downstream type or lint fixes.

Task fingerprints are limited to dependency synchronization and deterministic
leaf generation. A task that delegates through Task's structured child-task
commands must not declare `sources` or `generates`, because its fingerprint can
prevent those commands from evaluating their own inputs. The dependency checker
enforces this structural boundary without inferring policy from task names or
shell text. Correctness tasks such as E2E, coverage, and workflow sample checks
run when invoked; they may still use runner-internal caches. The local frontend
build is the explicit composite-leaf exception: it may use a fingerprint while
its inputs and output contract remain explicit and stable. Generator-owned
output directories should use the generator's directory contract; fixed
artifacts consumed independently should be declared separately without
duplicating the generator's entire file list.

CI caches are accelerators, not correctness authorities. The dependency checker
owns a closed set of cache roots for dependency stores, browser binaries, and
runner-internal caches; all other cache paths are rejected. Generated source,
coverage results, and final build output are regenerated or validated by the
owning command. Cache-hit conditions are owned by the setup job and rejected in
correctness jobs, without parsing step names or shell commands.

## Running Aggregate Tasks

For verbose aggregate tasks, run the Task CLI with grouped output and
error-only group printing, followed by the aggregate task name. This keeps
successful steps quiet and prints failing command output. Do not use this mode
when task stdout is the deliverable or when the task is long-lived and
interactive.

## Targeted Test Arguments

Test tasks forward arguments after `--` to their underlying runner. Use this
for focused verification before running the aggregate gate, for example
`task test:frontend -- frontend/src/features/chat/sessions/chatSaveCoordinator.node.test.ts`
or `task test:e2e:ci -- tests/e2e/multi_tab`. Multiple paths
or runner filters may be passed after the same `--`. Targeted arguments are for
individual runner tasks, not aggregate tasks such as `task test:all`, because a
single path or filter cannot be valid for every underlying runner.

Targeted Python pytest runs disable pytest-xdist by default so a small focused
run does not spend time starting workers. Full Python pytest runs keep their
parallel xdist defaults, and callers that need a different distribution can
still pass `XDIST_ARGS`.

## Starting the server

`task serve` starts the production server using the API host and port from the
runtime environment settings (`FILOMESA_API__HOST` and `FILOMESA_API__PORT`,
with application defaults when unset). `SystemConfig` does not own the server
binding. This setting is separate from a container's host port publishing,
which controls how a container port is exposed outside the container. Server
CLI options can be forwarded after Task's `--`
separator, for example `task serve -- --allow-insecure-cookies`. This flag is
an explicit opt-in for local HTTP development only and must not be used in
production.

The default `task test:e2e` run caps the normal full E2E phase at the worker
count owned by `E2E_NORMAL_CAP_LOCAL` in `taskfiles/Taskfile.vars.yml`, with
`--dist=loadfile`. A lower host-level `TEST_MAX_WORKERS` value is still honored,
but a higher value cannot raise this default cap. Since `task test:all` calls
this task, the aggregate gate receives the same protection. Explicit `XDIST_ARGS`
and dedicated investigation tasks may still override the default.

## Task ownership

Build tasks own generated artifacts and production output. Developer tasks own
dependency changes, previews, and explicitly requested source mutations.
Format tasks only transform source mechanically; unused translation-key removal
belongs to the explicit `dev:i18n:prune-unused` workflow. Test tasks own
correctness suites and coverage, while report-only measurements belong to the
`tool` namespace and do not gate correctness.

`task dev:frontend` generates the license inventory for both frontend bundles
and the locked runtime Python dependencies at `frontend/public/licenses.json`
before starting Vite. Vite serves that public asset automatically. Run
`task build:licenses` to refresh the inventory on its own or `task
lint:licenses` to regenerate it and check the application dependency licenses
against FiloMesa's license. The production image build additionally inventories
Debian packages from the final runtime image.

## lint:licenses

Regenerates the development third-party license inventory and checks npm and
runtime Python dependency declarations against the reviewed FiloMesa license
compatibility policy. Debian package notices remain in the inventory; their
licenses are not included in this compatibility check because co-installation
alone does not establish a combined work.

Dependency updates (`dev:dependencies:update`) first install the locked
toolchain through `build:setup:toolchain`, so tools added to `mise.toml` are
available without a separate setup step. They keep the package manager
declaration and production Docker base image versions aligned with the resolved
toolchain after refreshing its lockfile. They also refresh pinned GitHub Actions
commit SHAs through `dev:actions:pin:update`, and format TOML files with Taplo
and Biome-supported files, including dependency manifests and the pnpm lockfile.

`dev:dependencies:update` also refreshes the shared Postgres and SeaweedFS
version tags and updates their Compose, CI, and development Quadlet references
in the local checkout. Quadlet image pulls use the dev Compose definitions, so
they follow the same tags. Review the resulting diff and run the usual quality
gates before committing. Production Python, Node, and uv image versions remain
aligned with `mise.lock` through the toolchain synchronization task.

`@hey-api/openapi-ts` follows the `next` dist-tag and is excluded from the
`pnpm up --latest` step. The `latest` release requires the TypeScript compiler
API that the TypeScript 7 native package does not expose, so letting
`--latest` rewrite the pin breaks OpenAPI client generation. The update task
refreshes it separately with `@next`.

## Lint Ownership

`task lint` is composed of independently runnable groups (`lint:style`,
`lint:architecture`, `lint:contracts`, and others), each owning one class of
contract so a failure signals what kind of problem it is and a change only
needs to run the groups relevant to what it touched. See
[Lint Strategy](lint-strategy/README.md) for why the groups are structured this way,
what each one protects, and how to add a new custom lint check.

The regex policy has focused backend and frontend architecture tasks plus the
`lint:repo:regex-usage:non-production` task. Its production checks use the
reviewed policy baseline. The non-production check reports unmarked script and
test findings with error severity, but its Task has `ignore_error: true`; those
diagnostics do not fail that task or the aggregate build.
See [Regex Usage Policy](regex-usage.md).

## Adding Tasks

Add a task when the behavior is a stable developer workflow or CI quality gate.
Avoid tasks that only wrap a one-off command without improving consistency,
discoverability, or environment setup.

`taskfiles/Taskfile.lint.yml` keeps the `lint:all` aggregate and flattens in
section files (`Taskfile.lint.<group>.yml`) that own the tasks of one group.
Add a lint task to the section file of its group. Checkers that read Taskfiles
follow `flatten: true` includes, so split-out tasks are still audited.

The codebase line-count report is available as `task tool:count`. Its report
sections are independently runnable through `task tool:count:backend`,
`task tool:count:scripts-python`, `task tool:count:scripts-ts`,
`task tool:count:scripts-shell`, and `task tool:count:frontend`. Each measured
language group owns only the coverage generation it needs; the shell section
does not require a test run. Passing `-- --cached` to any of these tasks skips
coverage generation when its reports are current and reads the existing reports
under `coverage/`. A report is stale when it is missing or older than an input
source or test file for that section.
