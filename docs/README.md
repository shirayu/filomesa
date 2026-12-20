# Project Documentation

This directory contains user guides and developer documentation. Developer
documentation records the stable shape of the system: intent, boundaries,
contracts, ownership, and design rationale. It is not meant to mirror every
class, file, route, field, or task in the implementation.

## How To Use These Docs

- Start with [Development Entry Point](development.md) for the working loop.
- Use architecture docs to understand ownership and dependency direction before changing code.
- Use contract docs when changing API, workflow, storage, auth, or generated frontend types.
- Trust generated artifacts, lint, and tests for exhaustive current inventories.

## Writing And Maintenance Rules

- Prefer "why this boundary exists" over "where the code currently lives".
- Keep migration history, work reports, and unimplemented plans out of permanent documentation; record active contracts and ownership instead.
- Keep stable contracts explicit: accepted inputs, persisted meaning, ownership, compatibility behavior, and failure semantics.
- Avoid duplicating code-readable implementation lists. If a list changes whenever code changes, link to the source or owning generated artifact instead.
- Create a new document when it has a distinct reader, purpose, contract, or responsibility boundary, or when keeping that material in an existing document would make it harder to use.
- Keep examples short and normative. Delete examples that only restate obvious syntax.
- When policy is machine-checked, document the policy and the owning check, not every checked item.
- Update docs in the same change when behavior, contracts, or ownership boundaries change.

## User

User-facing setup and operating guides are published on the FiloMesa website.
This documentation index covers repository development and system contracts.

## Machine-Checked Coverage

Documentation lint verifies this index, Markdown formatting, docs links,
repository-relative inline paths, and line-number-free code references across
`docs/`. Workflow docs also have generated-contract checks for implemented
template namespaces and backtick-quoted step/trigger vocabulary. Task system docs
are checked separately against the Taskfile inventory. The documentation
line-count check warns on large pages and fails only above its configured hard
limit; use it as a review signal for natural splits, not as a reason to remove
stable contract content. Exact thresholds belong to `config/lint/line-counts.json`.

Narrative guidance outside those checked contracts is owner documentation. It
should explain the intended design, not serve as a generated mirror.

## Backend

- [Architecture Overview](backend/architecture/overview.md): layer ownership, dependency direction, and architectural rules.
- [Entities](backend/architecture/entities.md): domain model intent, semantic types, immutability, and aggregate revision policy.
- [Use Cases](backend/architecture/usecases.md): orchestration and transaction ownership.
- [Export Jobs](backend/architecture/export-jobs.md): durable whole-account export lifecycle, recovery, artifact retention, and ownership boundaries.
- [Repository And Unit Of Work](backend/architecture/repository_persistence.md): repository, unit-of-work, persisted mutation policy, and stop/finalize contracts.
- [Data Integrity](backend/architecture/data_integrity.md): query/command separation, cancellation-safe persistence, aggregate, conditional revision update, and identifier patterns.
- [Configuration](backend/architecture/configuration.md): configuration ownership, DI, and runtime settings boundaries.
- [Providers](backend/architecture/providers.md): provider adapter contract, streaming expectations, cleanup, and error mapping.
- [Provider Model Catalog](backend/architecture/providers/model-catalog.md): provider metadata normalization, model capabilities, recommendations, and input/context limits.
- [Chat Sampling Parameters](backend/architecture/providers/sampling-parameters.md): typed sampling values, llama.cpp wire keys, and SDK request-body handling.
- [Structured Output](backend/architecture/providers/structured-output.md): `response_format` wire contract, validation, and continuation rejection.
- [Provider Streaming Contract](backend/architecture/providers/streaming-contract.md): typed internal chat events, adapter boundaries, and streaming behavior.
- [Provider Streaming Failure and Cleanup](backend/architecture/providers/streaming-failures.md): SDK failure classification and cleanup precedence.
- [Provider Stream Wire Contract](backend/architecture/providers/stream-wire-contract.md): SSE delta shape and reasoning/content normalization at the adapter boundary.
- [Provider Optional Capabilities](backend/architecture/providers/capabilities.md): dynamic model management and runtime performance telemetry contracts.
- [Provider Upstream Schema Snapshots](backend/architecture/providers/upstream-schema-snapshots.md): frozen llama-swap and LiteLLM upstream schema records.
- [llama-swap Eligibility](backend/architecture/providers/llama-swap.md): v278 version floor, draft-test compatibility, and health-check timeout semantics.
- [Error Handling](backend/architecture/error_handling.md): application error contract, HTTP/conflict mapping, streaming errors, and generated frontend synchronization.
- [Database Baseline](backend/architecture/database_baseline.md): fresh provisioning, retained database adoption and upgrade, and current database artifact ownership.
- [Backend Testing](backend/testing.md): backend test strategy and coverage responsibilities.

## Frontend

- [Architecture Overview](frontend/architecture/overview.md): frontend ownership entry point, state, side effects, and links to focused contracts.
- [Chat Architecture](frontend/architecture/chat/README.md): chat experience contract and links to focused chat contracts.
- [Chat Experience](frontend/architecture/chat/experience.md): cross-cutting chat continuity expectations.
- [Chat Decision Action](frontend/architecture/chat/decision.md): Decision conversations and typed decision actions in chat.
- [Chat Persistence](frontend/architecture/chat/persistence.md): canonical ownership, revision coordination, and mutation recovery gates.
- [Chat Streaming](frontend/architecture/chat/streaming.md): stream state, stream metadata, partial recovery, and terminal actions.
- [Chat Save Status](frontend/architecture/chat/save-status.md): persisted-action outcomes, saved proof, and recovery failure ownership.
- [Chat Content](frontend/architecture/chat/content.md): message content, generation metadata, and model/provider display boundaries.
- [Chat Media](frontend/architecture/chat/media.md): attachment lifecycle, persisted media references, and filename/identity contracts.
- [Chat Workflow](frontend/architecture/chat/workflow.md): request-time workflow patches, interaction UI, and session-scoped cleanup.
- [Chat Runtime UI](frontend/architecture/chat/runtime-ui.md): chat visible-state continuity, scrolling, rendering, drag/drop, and modal coordination.
- [Chat Message Navigation Minimap](frontend/architecture/chat/message-navigation-minimap.md): scrollbar-gutter minimap's visible-range snapshot, open lifecycle, and row highlight.
- [Chat Notifications](frontend/architecture/chat/notifications.md): chat-specific notification routing and app-global owner handoff.
- [UI Contracts](frontend/architecture/ui.md): display-category ownership, route metadata, React content-model rules, and frontend visual boundaries.
- [Typography](frontend/architecture/typography.md): semantic body text scale, chat message body sizing, and the arbitrary-font-size lint boundary.
- [Layout Contracts](frontend/architecture/layout.md): page templates, body primitives, layout density, and persistent positioning.
- [Modal Layout Contracts](frontend/architecture/modal-layout.md): modal templates, dialog chrome, and modal body density.
- [Settings](frontend/architecture/settings.md): Admin settings, user settings, dirty-state editing, and region-scoped generated contracts.
- [Settings Shipped Defaults](frontend/architecture/settings-defaults.md): per-row default hint contract, reset behavior, and the owning type check.
- [Model Runtime](frontend/architecture/model-runtime.md): app-wide model-control lifecycle and running-model status ownership.
- [User Settings](frontend/architecture/user-settings.md): grouped API and portable settings contracts, ownership, and migration boundary.
- [Title Generation Settings](frontend/architecture/title-generation-settings.md): dedicated settings page, model selection, startup, lease, and failure behavior.
- [Notifications](frontend/architecture/notifications.md): notification provider ownership, toast/history behavior, settings, and workflow notification adaptation.
- [Notification Error Boundary](frontend/architecture/notification-error-boundary.md): validated API error trust boundary and explicit notification projection.
- [Routing](frontend/architecture/routing.md): URL ownership and session synchronization.
- [Local Storage](frontend/architecture/localstorage.md): persisted browser state boundary.
- [Contract Literals](frontend/architecture/contract-literals.md): generated literal consumption policy.
- [Frontend Testing](frontend/testing.md): frontend test strategy and guardrail coverage.

## Workflow

- [Workflow Index](workflow/README.md): workflow documentation reading order.
- [Concepts and Model](workflow/concepts-and-model.md): purpose, terminology, scope, and runtime model.
- [Execution and State](workflow/execution-and-state.md): ordering, control semantics, mutation rules, and persistence.
- [Workflow UI Interactions](workflow/ui-interactions.md): chat UI interaction contract built on workflow runtime.
- [Validation and Operations](workflow/validation-and-operations.md): validation ownership, rollout policy, security, observability, and generated contracts.
- [JSON Contract](workflow/json-contract/README.md): workflow JSON model, triggers, steps, params, and execution history.
- [Workflow Core Models](workflow/json-contract/core.md): persisted model semantics and numeric defaults checked against generated constants.
- [Workflow Triggers](workflow/json-contract/triggers.md): trigger vocabulary policy and event payload semantics.
- [Workflow Steps](workflow/json-contract/steps.md): step vocabulary policy, common I/O, and error precedence.
- [Workflow Step Parameters](workflow/json-contract/step-params.md): semantic expectations for generated step parameter schemas.
- [Workflow Execution History](workflow/json-contract/execution-history.md): durable execution-history record intent.
- [Workflow Lint and Examples](workflow/json-contract/lint-and-examples.md): lint/sample coverage policy.

## Cross-Cutting

- [Development](cross-cutting/development.md): repository-wide coding and review policy.
- [Third-Party License Compatibility](cross-cutting/license-compatibility.md): reviewed license compatibility policy and its lint gate.
- [browser-check](cross-cutting/browser-check.md): isolated deterministic browser-check workflow, fake upstream, and run ownership.
- [Semantic Types](cross-cutting/semantic-types.md): policy-covered identifier and byte-size boundary policy.
- [Closed-Contract Widening](cross-cutting/closed-contract-widening/README.md): frontend checker scope for closed-contract brands silently widening to primitives at boundaries.
    - [Why CCW Exists](cross-cutting/closed-contract-widening/why.md): the widening problem and the conservative trusted-candidate design rationale.
    - [Core Concepts](cross-cutting/closed-contract-widening/concepts.md): runtime trust/payload, owner/leaf, slot, and fail-closed design commitments.
    - [Detection Pipeline](cross-cutting/closed-contract-widening/pipeline.md): the 7-stage responsibility chain and frozen handoff contract.
    - [Scope and Decisions](cross-cutting/closed-contract-widening/scope-and-decisions.md): supported scope, five-tier classification, clean-run interpretation, and fixed decision order.
    - [Classification Rules](cross-cutting/closed-contract-widening/classification-rules.md): the stable Classifier rules for trusted and rejected target provenance.
    - [Extraction Rules](cross-cutting/closed-contract-widening/extraction-rules.md): the stable Extractor and Metadata resolver rules for destination slots, owner/leaf evidence, and declaration identity.
    - [Implementation Map](cross-cutting/closed-contract-widening/implementation.md): concrete runtime types, stage functions, integration entry points, and acceptance structures.
    - [Acceptance Contract](cross-cutting/closed-contract-widening/acceptance.md): independent scope evidence, scenario fixtures, stage consumption, and contract-change routing.
    - [Ownership](cross-cutting/closed-contract-widening/ownership.md): vocabulary, source identity, reviewed-boundary registry, exemption, and remediation ownership.
    - [Scope Reference](cross-cutting/closed-contract-widening/scope-reference.md): generated listing of every acceptance-inventory case by scope tier.
- [Tasks](cross-cutting/tasks.md): Taskfile design and quality-gate ownership.
- [Task Split Contracts](cross-cutting/task-split-contracts.md): Independent ownership, source coverage, active manifests, and project-scoped closure for large contract-driven task splits.
- [Contract Proof Review](cross-cutting/contract-proof.md): proof shapes for contract-driven completion criteria, mutation evidence, round-trip evidence, and non-effect checks.
- [Lint Strategy](cross-cutting/lint-strategy/README.md): why lint is grouped by contract and what each group protects.
    - [Test-Quality Gates](cross-cutting/lint-strategy/test-quality.md): exemptions, inventories, promotion, and scenario coverage policy.
    - [Checker Design](cross-cutting/lint-strategy/checker-design.md): when custom analysis is justified and how to keep it bounded.
- [Regex Usage Policy](cross-cutting/regex-usage.md): AST candidate boundaries, reviewed dispositions, exceptions, and migration enforcement.
- [Custom Lint Scripts](cross-cutting/lint-custom-scripts.md): naming convention, how to add a custom lint check, and `.lint-guide.toml` metadata.
- [Repository Tools](cross-cutting/repository-tools.md): scripts/config ownership, public entrypoints, generated artifacts, and tooling contract boundaries.
- [Infrastructure](cross-cutting/infrastructure.md): external dependencies and configuration ownership.
- [Application Release Version](cross-cutting/application-release-version.md): the single application version source, date-based release order, and exposed consumers.
- [Container](cross-cutting/container/README.md): development and production container service/secret-boundary contracts.
    - [Container Topology](cross-cutting/container/topology.md): shared bootstrap/credential design, startup order, and the service/volume inventory for both deployments.
    - [Development Container](cross-cutting/container/dev.md): development environment contract and dev-only extensions.
    - [Production Container](cross-cutting/container/prod.md): production deployment topology ownership and hardening contract.
        - [Production Build and Compatibility](cross-cutting/container/prod-build.md): image revision metadata, build command, and version-info contract.
        - [Podman Healthcheck Risk](cross-cutting/container/prod-podman-healthcheck.md): rootless Podman `exec` incompatibility and its temporary workaround.
- [Multi-Tab Runtime](cross-cutting/multi-tab/README.md): source-of-truth, runtime hint, recovery, UX continuity, and revision boundaries across browser tabs.
    - [Multi-Tab Guide](cross-cutting/multi-tab/guide/README.md): beginner reading path for state classes, runtime hints, revision batons, scenarios, and visual references.
        - [Multi-Tab Concepts](cross-cutting/multi-tab/guide/concepts.md): backend truth, tab-local state, runtime hints, revisions, settled runtime history, and saved/visible/settled vocabulary.
        - [Multi-Tab Scenarios](cross-cutting/multi-tab/guide/scenarios.md): logout, refresh, cross-tab save, conflict, stream/Stop, and missed-event recovery walkthroughs.
        - [Multi-Tab Visual Reference](cross-cutting/multi-tab/guide/visual-reference.md): compact diagrams for state placement, hint recovery, revision batons, saved proof, and stream-safe apply.
    - [State Classes](cross-cutting/multi-tab/state-classes.md): the five state classes every tab's values fall into and their cross-tab rules.
    - [Event And Recovery Contract](cross-cutting/multi-tab/events.md): cross-tab event/storage-event effects, subscriber targeting, and missed-event convergence.
    - [Generation Hint Contract](cross-cutting/multi-tab/generation-hint.md): lossy cross-tab generating hint broadcast, episode tracking, and self-clearing owners.
    - [Auth And Refresh Ownership](cross-cutting/multi-tab/auth-refresh.md): refresh coordination, auth-required marker ownership, and cross-tab auth convergence.
    - [Chat Revision Ownership](cross-cutting/multi-tab/chat-revision.md): persisted mutation revision sources and the frontend revision coordinator contract.
    - [Streaming And Abort Recovery](cross-cutting/multi-tab/streaming-recovery.md): stream terminal action ownership, revision recovery, and save-status derivation.
- [Durable Settlement Runtime](cross-cutting/durable-settlement-runtime/README.md): durable action, settlement projection, runtime history, recovery, version, epoch, and cutover ownership.
    - [Durable Settlement Ownership](cross-cutting/durable-settlement-runtime/ownership.md): final owner map, source-of-truth policy, compatibility boundaries, and semantic identities.
    - [Runtime History](cross-cutting/durable-settlement-runtime/runtime-history.md): settled/unsettled history, display-query limits, probes, and portable export/import separation.
    - [Frontend Reconciliation](cross-cutting/durable-settlement-runtime/frontend-reconciliation.md): session-scoped facade, validated apply, acknowledgment, and mutation-gate handoff.
    - [Durable Actions](cross-cutting/durable-settlement-runtime/durable-actions.md): admission, lifecycle, settlement, fallback, and provider authority boundaries.
    - [Stop And Stream Process](cross-cutting/durable-settlement-runtime/stop-and-stream-process.md): Stop completion, stream process priority, heartbeat, cleanup, and cross-instance convergence.
    - [Runtime Contract Version](cross-cutting/durable-settlement-runtime/runtime-contract-version.md): public route version fence and upgrade-required frontend/CLI handoff.
    - [Runtime Write Epoch](cross-cutting/durable-settlement-runtime/runtime-write-epoch.md): protected DB write capability, token secrecy, and runtime/operator role separation.
    - [Runtime Cutover](cross-cutting/durable-settlement-runtime/runtime-cutover.md): ordered cutover, preflight freshness, traffic two-phase effects, and forward fix.
- [Auth](cross-cutting/auth.md): authentication, authorization, token, and settings boundaries.
- [Password Storage](cross-cutting/auth-password-storage.md): Argon2id-only hashing, bounded offload, and operator reset contract.
- [API Key Authentication and Authorization](cross-cutting/auth-api-keys.md): API-key scope, effective role, and saved account-role separation.
- [Local Password Login Admission](cross-cutting/auth-login-admission.md): process-local throttling, dummy verification, and isolated password-processing capacity.
- [Origin Admission](cross-cutting/auth-origin-admission.md): trusted-origin decision table, credential precedence, and proxy assumptions for cookie-backed requests.
- [Auth Identity](cross-cutting/auth-identity.md): user, local credential, and federated identity ownership.
- [Auth Session Management](cross-cutting/auth-session-management.md): owner-scoped browser session listing and revocation.
- [User Expiration](cross-cutting/user-expiration.md): database-clock account admission and credential precedence.
- [CLI](cross-cutting/cli.md): command-line contract, local state, chat revision use, and server interaction model.
- [Database](cross-cutting/database.md): persistence boundaries, database provisioning, and repository expectations.
- [System One API](cross-cutting/system-one-api.md): stateless typed-decision endpoint, image asset reference, and response trust boundary.
- [Storage](cross-cutting/storage.md): media storage lifecycle, object keys, safety, and cleanup.
- [Maintenance](cross-cutting/maintenance.md): scheduled/background job contract, chat revision conflict handling, and lifecycle.
- [Security](cross-cutting/security.md): platform security principles.
- [URL Domains](cross-cutting/url-domains.md): reserved-domain policy for tests and docs.
- [E2E Testing](cross-cutting/test.e2e.md): end-to-end ownership and coverage expectations.
