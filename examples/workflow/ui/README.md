# Workflow UI Samples

This directory contains sample workflow definitions for UI interactions, using the `events[]` workflow structure:

- `trigger.chat.session_opened`
- `trigger.chat.workflow_ui_action`
- `trigger.chat.stream_finished`
- `trigger.chat.user_message_submitted`
- `step.notify.user`
- `step.ui.show_interaction`
- `step.ui.set_compose_input`
- `step.guard.cooldown`

These samples are designed to show practical chat-screen UI behaviors instead of request mutation before generation starts.

## What These Samples Demonstrate

- session-scoped notices shown when a chat becomes active
- practical action buttons that pre-fill the composer
- text input interactions that submit a scalar value through `workflow_ui_action`
- post-stream suggestion buttons that pre-fill the composer on click
- toast notifications for submitted messages and non-successful stream endings
- `when` conditions that branch on `event.chat.*`, `event.interaction.*`, or `event.stream.*`

## Files

### `session-opened-temp-chat-welcome.json`

Shows a clear notice when a temporary chat is opened or when the page loads while a temporary chat is active.

- ✅ With:
  > A user opens a new temporary chat, or reloads the page while staying in temporary-chat mode. The interaction bar shows a notice that the session is not persisted unless explicitly saved.

- ⚪ Without:
  > The same temporary-chat entry happens, but there is no workflow-driven reminder in the interaction bar, so the user may miss that the chat is temporary.

### `session-opened-session-switch-tip.json`

Shows a lightweight orientation notice after switching to another saved session.

- ✅ With:
  > A user switches from one saved chat to another. The interaction bar shows a short reminder to review recent context before sending a follow-up.

- ⚪ Without:
  > The same session switch occurs, but no workflow-driven reminder appears, so the user has less guidance about what changed.

### `quick-reply-actions.json`

A single workflow that demonstrates practical action buttons: buttons appear when a saved session opens, and clicking either one inserts a reusable prompt into the composer.

- **`show-quick-actions` event**: `trigger.chat.session_opened` — shows "Summarize" and "Next actions" buttons when a saved session is opened.
- **`handle-summarize` event**: `trigger.chat.workflow_ui_action` — matches on `payload.action = "summarize_thread"`, then writes a summary prompt into the composer.
- **`handle-next-actions` event**: `trigger.chat.workflow_ui_action` — matches on `payload.action = "suggest_next_actions"`, then writes a next-actions prompt into the composer.

- ✅ With:
  > A user opens a saved chat session. The interaction bar shows two buttons. Clicking either fires `trigger.chat.workflow_ui_action`, and the matching workflow fills the composer with a useful prompt.

- ⚪ Without:
  > The session opens with no workflow-driven quick actions in the interaction bar.

### `reply-suggestions.json`

After each AI response, runs an LLM to generate 3 reply candidates and shows them as buttons in the interaction bar. Clicking a button inserts the text into the composer input.

- **`generate-suggestions` event**: `trigger.chat.stream_finished` with `when: event.stream.status == "finished"` — calls `step.run.llm_task` to generate candidates, converts non-empty output lines to an array with `step.transform.text_list`, then shows them as a `button_group` via `step.ui.show_interaction` with `options_from` and `clear_on_action: false`.
- **`handle-suggestion-click` event**: `trigger.chat.workflow_ui_action` — uses `step.ui.set_compose_input` to write `{{event.interaction.value}}` into the composer.

- ✅ With:
  > The AI responds. After the stream finishes, 3 reply-candidate buttons appear in the interaction bar. Clicking one inserts the candidate text into the composer input, ready to send or edit, while keeping the suggestions visible for review or reselection.

- ⚪ Without:
  > The AI responds normally with no suggestion buttons.

### `user-message-submitted-notice.json`

Shows a toast notification immediately after a user message is submitted.

- **`notify-user-message-submitted` event**: `trigger.chat.user_message_submitted` — uses `step.notify.user` to show the submission source and submitted message content.

- ✅ With:
  > A user sends or resends a message. A toast shows which submission path fired and includes the submitted content.

- ⚪ Without:
  > The message is submitted normally with no workflow-driven toast.

### `text-input-feedback.json`

Shows an `input/text_input` interaction when a session opens and turns the submitted text into a composer prompt.

- **`show-feedback-input` event**: `trigger.chat.session_opened` — renders a text input in the interaction bar.
- **`handle-feedback-input` event**: `trigger.chat.workflow_ui_action` — applies `step.guard.cooldown`, then uses `step.ui.set_compose_input` with `{{event.interaction.value}}`.

- ✅ With:
  > A user types feedback into the workflow input. The workflow inserts a revision prompt into the composer, while the cooldown prevents rapid repeated submissions.

- ⚪ Without:
  > No workflow-owned text input appears, so the user must manually write the revision prompt.

### `stream-error-notifier.json`

Shows a warning toast when a stream ends with `status = "error"` or `status = "aborted"`.

- **`notify-stream-error-or-abort` event**: `trigger.chat.stream_finished` — branches on terminal stream status and calls `step.notify.user`.

- ✅ With:
  > A stream fails or is aborted. The workflow displays a warning toast that includes the terminal status and available normalized error message.

- ⚪ Without:
  > The stream still ends, but no workflow-driven toast is emitted from `stream_finished`.

## Notes

- There is no wait-and-resume interaction model. Showing an interaction does not pause the workflow for later continuation.
- `trigger.chat.workflow_ui_action` is scoped to the owner workflow via `event.interaction.workflow_id` before `when` is evaluated.
- If no owner workflow event matches a UI action, the owner workflow's interaction state is cleared. If two or more events match, the definition is ambiguous and fails.
- `trigger.chat.stream_finished` interactions replace the previous `stream_finished` interaction bar state on each run. Other trigger sources (e.g. `session_opened`) are not affected.
- `step.notify.user` emits a toast and does not store the notification message in execution history.
- Validate changes with `task lint:contracts:workflow` and, when working only in this directory, `uv run python /repo/scripts/lint/py/contracts/check_workflow_definitions.py --paths examples/workflow/ui/*.json`.
