# Frontend / Architecture / Chat

Chat architecture contracts are split by the runtime boundary a change can
affect.

## Contract Map

| contract | change risk | owner boundary |
| --- | --- | --- |
| [Decision Action](decision.md) | Decision conversations, typed requests and results, and their chat-page lifecycle. | Decision composer and saved message-pair behavior. |
| [Experience](experience.md) | Submitted turns, edit/continue actions, drafts, focus, or controls can stop feeling like one continuous chat workflow. | Cross-cutting chat continuity expectations that every focused contract preserves. |
| [Persistence](persistence.md) | Persisted sessions, messages, revisions, or cross-tab invalidation can diverge from backend truth. | Backend canonical ownership, revision coordination, and mutation recovery gates. |
| [Streaming](streaming.md) | Stream buffers, partial results, terminal actions, or revision recovery can drift during an active turn. | Tab-local stream state, stream metadata, partial recovery, and terminal action handling. |
| [Save Status](save-status.md) | The UI can claim a chat action is saved without backend proof, or leave failures with the wrong owner. | Persisted-action outcomes, saved-state proof, and recovery failure classification. |
| [Content](content.md) | Rendered text, search text, provider payloads, generation metadata, or model facts can be conflated. | Message content shape, visible text derivation, generation metadata, and model/provider display boundaries. |
| [Media](media.md) | Draft uploads, failed uploads, persisted assets, filenames, or media identities can be detached incorrectly. | Attachment lifecycle, persisted media references, and filename/identity contracts. |
| [Workflow](workflow.md) | Workflow patches or interaction UI can mutate arbitrary chat internals or leak across sessions. | Request-time workflow patches, workflow interaction UI, and session-scoped cleanup. |
| [Runtime UI](runtime-ui.md) | Scroll, rendering, drag/drop, modal, or focus behavior can break chat continuity. | Runtime interaction coordination outside persistence contracts. |
| [Message Navigation Minimap](message-navigation-minimap.md) | The minimap can drift from the main viewport's visible range or scroll it directly. | Scrollbar-gutter minimap's visible-range snapshot, open lifecycle, and row highlight. |
| [Notifications](notifications.md) | Chat failures can toast twice, bypass notification history, or be mistaken for persistence proof. | Chat-specific notification routing and the app-global notification owner handoff. |

## Notes

This map is not a reading order. Start with the row whose change risk matches
the behavior being changed, then follow links from that contract when a boundary
crosses into another area.
