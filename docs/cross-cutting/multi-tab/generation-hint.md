<!-- implementation-symbols
Purpose: List every concrete implementation symbol referenced by this page so
repository checks can detect drift between the documentation and the code.
Keep this manifest in sync when referenced symbols are added, renamed, moved,
or removed. This block is machine-readable and does not define a public API.

filomesa/domain/value_objects/cross_tab_event.py:
  - ChatSessionGenerationPhase
  - CrossTabEventType
frontend/src/features/chat/hooks/useChatStreaming.ts:
  - useChatStreaming
frontend/src/features/chat/sessions/chatSessionGenerationEvents.ts:
  - GENERATION_HINT_EXPIRY_MS
  - GENERATION_HINT_HEARTBEAT_INTERVAL_MS
frontend/src/features/chat/sessions/useChatCrossTabGenerationHint.ts:
  - useChatCrossTabGenerationHint
-->

# Multi-Tab / Generation Hint Contract

The canonical session snapshot cannot show another tab's in-flight generation
until its persisted terminal, so the streaming tab broadcasts a lossy display
hint: `started` when a generation episode begins, a `heartbeat` on a fixed
interval while it runs, and `ended` at its terminal. The transport payload is
closed to the session ID, a semantic generation episode identity, and the
phase; envelope parsing stays owned by the cross-tab service contract in
[Event And Recovery Contract](events.md).

The episode identity exists only to bind an episode's start, heartbeats, and
terminal together so a receiver can match the terminal against the start. It
is not the transport event ID, a session revision, or an exported telemetry
identity. The closed event-type and phase vocabularies (`CrossTabEventType`,
`ChatSessionGenerationPhase`) are Python `StrEnum` SoT in
`filomesa/domain/value_objects/cross_tab_event.py`, generated into
`frontend/src/types/api/contracts.gen.ts` like the other cross-tab
vocabularies.

## Non-Canonical Display Boundary

The receiving tab tracks episodes as a tab-local, non-persistent hint and
never as canonical state. The hint does not drive data convergence, revision
recovery, or mutation permission, and it is never persisted or re-published as
a cross-tab event source. Losing any phase degrades only decoration:
`chat.session.changed(saved)` still starts canonical recovery through the
session sync subscriber on its own, and a missed or stale hint cannot block a
terminal's canonical convergence.

## Producers

`frontend/src/features/chat/sessions/chatSessionGenerationEvents.ts` owns the
phase publishers and the heartbeat cadence (`GENERATION_HINT_HEARTBEAT_INTERVAL_MS`).
It is wired at the guarded stream lifecycle in `useChatStreaming`, where the
broadcast is created immediately before the stream body so the terminal `ended`
in the stream `finally` always pairs with `started`. Sessions without a
persisted identity do not broadcast.

The same module owns the subscriber expiry deadline
(`GENERATION_HINT_EXPIRY_MS`), keeping both hint timing constants in one
producer contract. The episode identity is a fresh random UUID wrapped in a
branded type, with injection points for the identifier and timer generators
in tests. `stop()` is idempotent and publishes `ended` only after clearing
the heartbeat interval, so a terminal is never followed by a stray heartbeat
or a second `ended`.

## Self-Clearing Paths

Every clear path is self-clearing, each with one owner in
`useChatCrossTabGenerationHint`:

| clear path | behavior |
| --- | --- |
| Matching terminal | `ended` clears only the episode whose identity matches; a stale or foreign terminal is a non-effect. |
| Session deletion | Deletes every episode recorded for the deleted session. |
| Heartbeat expiry | A named production deadline (`GENERATION_HINT_EXPIRY_MS`), longer than the heartbeat interval plus tolerated delay, self-clears episodes without a fresh heartbeat. |
| Focus/visibility canonical re-check | Canonical state cannot prove an in-flight cross-tab generation, so focus or visibility return drops every tracked hint across all sessions; the next heartbeat repopulates a still-active episode. False negatives after background suspension are tolerated. |
| Leaving the session | Switching sessions clears the hint entry for the session being left behind. |
| Unmount | Clears every tracked episode and timer. |

The subscriber tracks episodes per session, so concurrent episodes in one
session stay distinct. A heartbeat re-establishes the hint for its named
episode, which recovers from a lost `started` event or a focus re-check within
one heartbeat interval. `chat.session.changed` is intentionally not consumed
by the hint subscriber and never directly clears another episode's hint.

## Display Surface

The hint renders as an auxiliary badge on the chat page. The badge is a
display-only projection of the tracked episode map; it carries no interaction
contract and is not a status proof.

The representative browser acceptance in
`tests/e2e/multi_tab/test_multi_tab_generation_hint.py` owns the production
two-page start-to-matching-terminal journey. Focused lifecycle tests own lost
transport, expiry, concurrent episodes, and other phase permutations; the
browser scenario does not promote the lossy hint into canonical convergence
evidence.
