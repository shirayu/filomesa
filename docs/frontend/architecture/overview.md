# Frontend / Architecture / Overview

The frontend is feature-oriented. Shared code exists to support features, not to
become a second application layer with its own business contracts.

This page is the entry point for frontend ownership rules. Detailed contracts
live in the focused documents linked below.

## Responsibilities

Feature modules own user workflows, local orchestration, and view state for
their domain. Shared modules own reusable UI primitives, generated clients,
storage helpers, test utilities, and framework integration that is genuinely
cross-feature.

Frontend code consumes backend contracts through generated TypeScript types,
clients, and runtime constants. Do not duplicate backend value sets by hand.
See [Contract Literals](contract-literals.md) for the generated contract
consumption policy.

Shared modules do not import feature implementations. A cross-feature need
must have a contract owned outside the feature tree, an adapter implemented by
the owning feature, and production wiring at the application composition root.
`application-route-composition.tsx` and its layout companion
`application-layout-composition.tsx` also supply feature UI through shared
layout slots. User-scoped slots, such as the session list, are offered only
where a user-setting provider exists: authenticated and admin routes, and
public main-shell routes for a signed-in visitor. The frontend architecture check enforces the import direction.

## Chat And Workflow

Chat is the primary product surface and workflow automation is centered on chat.
Workflow runtime behavior in the frontend is intentional: workflow definitions
are validated by backend contracts, but standard workflow execution currently
happens in the browser for chat interactions.

The chat feature owns:

- message rendering and interaction;
- composer state and attachments;
- workflow trigger evaluation and step execution;
- request-time state patches allowed by workflow;
- stream lifecycle and UI synchronization.

Backend remains the source of truth for persisted sessions, messages, media,
workflow definitions, and execution-history records. See
[Chat Architecture](chat/README.md) for the chat entry point,
[Chat Experience](chat/experience.md) for continuity expectations,
[Chat Persistence](chat/persistence.md) for revision boundaries,
[Chat Streaming](chat/streaming.md) for stream recovery,
[Chat Save Status](chat/save-status.md) for saved-state proof, and
[Chat Content](chat/content.md), [Chat Media](chat/media.md), and
[Chat Workflow](chat/workflow.md) for message, attachment, and workflow
contracts.

## State And Side Effects

Server state should flow through generated clients/query hooks. Browser
persistence uses the shared storage API and `STORAGE_KEYS`; direct
`localStorage.*` access is not allowed. See
[Local Storage](localstorage.md) for persisted browser-state ownership.
Clipboard writes use the shared clipboard utility, which rejects when the
browser fallback reports that copying failed.

App-global lifecycle effects must be owned by a Provider, Manager, PageEffects,
or Facade. Hidden Dialog, Sheet, or Popover content must not run query hooks
unless the query is gated by open state, conditionally mounted, or explicitly
exempted.

Timers in component and hook files are tied to the owner's lifetime. A timer
started from an event handler or callback uses `useTimeoutScheduler`, which drops
the pending callback on unmount; a timer created inside an effect is cleared by
that effect's cleanup. Direct `setTimeout`/`setInterval` calls outside an effect
in those files need a reasoned `timer-lifecycle-exempt` exemption, owned by
`lint:ux:timer-lifecycle`. Existing exemptions are legacy sites to migrate, not a
pattern to copy.

App-global component trees mounted outside `<Router>` in `App.tsx` render for
unauthenticated users and must not depend, directly or transitively, on
Providers scoped to authenticated-only routes. The notification tree has the
strictest version of this rule because `NotificationSystemProvider` is mounted
outside authenticated route providers. See [Notifications](notifications.md)
for that boundary.

Polling that lives entirely inside a query hook's options, such as a TanStack
Query `refetchInterval`, is ordinary server-state fetching, not an app-global
lifecycle effect. The query owns its own mount/unmount lifecycle through the
component that calls it, so it does not need Provider/Manager/PageEffects/
Facade ownership or an exemption comment. That owner requirement targets
manually created side effects (`setInterval`, `addEventListener`, singleton
subscriptions) that outlive a single component's render.

## UI And Layout

Feature surfaces own task continuity and product behavior; reusable components
provide mechanics. See [Experience Ownership](ui.md#experience-ownership).

Frontend-wide display categories, route metadata, React content-model rules,
and domain-status color ownership are documented in [UI Contracts](ui.md).

Page templates, modal templates, body primitives, persistent positioning, and
settings-form layout density are documented in [Layout Contracts](layout.md).

## Routing

URL state is a public contract when it supports deep links or refresh recovery.
Keep router synchronization narrow and loop-safe. Session-owned state should not
be encoded into the URL unless it is intentionally shareable or restorable.

See [Routing](routing.md) for the current chat URL contract.

## Settings

Admin settings and personal user settings share generated-contract,
region-scoped write, draft, dirty-state, and page-template rules. See
[Settings](settings.md) for Admin settings, User Settings,
auth setting state, leave confirmation, and model metadata boundaries.

## Notifications

Notifications are an app-global frontend domain with their own lifecycle owner,
toast/history split, error bridges, user-setting behavior, and workflow-step
adaptation. See [Notifications](notifications.md) for the notification contract.
