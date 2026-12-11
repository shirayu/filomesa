# Multi-Tab Guide

This guide is the learning path for multi-tab behavior. It explains the core
model before sending readers to the owner documents that define stable
contracts.

## Reading Path

1. Read [Concepts](concepts.md) for the problem model, the three design
   principles, the five state classes, revision baton rules, and the difference
   between saved, visible, and settled.
2. Read [Scenarios](scenarios.md) to see logout, refresh, cross-tab save,
   conflict, stream/Stop, and event-loss behavior as short walkthroughs.
3. Read [Visual Reference](visual-reference.md) when choosing a state owner or
   checking how runtime hints, revision recovery, and saved proof connect.
4. Read [State Classes](../state-classes.md) when a change introduces or moves
   browser-held state.
5. Read [Event And Recovery Contract](../events.md) when a change publishes,
   subscribes to, defers, or recovers from cross-tab hints.
6. Read [Auth And Refresh Ownership](../auth-refresh.md) for browser-session
   truth, refresh coordination, and auth-required marker ownership.
7. Read [Chat Revision Ownership](../chat-revision.md) before changing
   persisted chat mutations or revision commits.
8. Read [Streaming And Abort Recovery](../streaming-recovery.md) before
   changing stream terminal actions, Stop behavior, or generated-content
   recovery.
9. Read [Durable Settlement Runtime](../../durable-settlement-runtime/README.md)
   when a change touches durable actions, settlement projection, runtime
   history, recovery supervision, runtime versions, write epochs, or cutover.

## Quick Model

The backend owns correctness. Browser tabs own local rendering and interaction.
Cross-tab events only wake other tabs up sooner; recovery through backend
verification and canonical refetch is what makes missed events safe.

Persisted chat mutations use backend revisions. A tab sends the revision it
observed, the backend accepts only if that revision is current, and successful
backend responses pass the next revision baton forward. Frontend state,
cross-tab payloads, and cache rows do not invent revisions.

Some facts sound similar but are separate contracts:

| Term | Meaning |
| --- | --- |
| Saved | Backend evidence proves the required persisted steps for the UI action and the expected targets. |
| Visible | The current tab still shows the completed or recoverable local result without requiring reload. |
| Settled | Runtime history has produced a validated snapshot that may be applied as canonical message-tree state. |

## Structure Contract

Guide pages are allowed to summarize concepts, workflows, and scenarios. They
must not become the source of truth for endpoint lists, artifact inventories,
contract row counts, retired task identifiers, or historical unresolved items.
Those details belong to generated artifacts, fixtures, owning checks, or task
planning records.

Guide pages should remain within the repository's configured hard limit. Treat
the warning threshold as a prompt to review the page's reader and purpose. If a
guide needs to explain both a beginner concept and an owner contract, split the
beginner narrative here and link to the owner document instead of embedding the
contract twice; do not split a coherent guide solely because it reached the
warning threshold.
