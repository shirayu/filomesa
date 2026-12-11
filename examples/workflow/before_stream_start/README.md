# Workflow Before-Stream Samples

This directory contains sample workflow definitions for `trigger.chat.before_stream_start`.

These samples are designed to show cases where workflow automation is meaningfully different from a static preset:

- they can apply language and prompt-template defaults before generation starts
- they can append request-scoped reminder messages without changing saved chat content
- they react to request source kinds such as edit, regenerate, continue, and title generation
- they avoid depending on the user's message language
- they combine request tuning and prompt strategy changes

## Files

### `always-reply-in-japanese.json`

Sets a single system instruction that makes every outgoing request prefer Japanese responses.

- ✅ With:
  > A user asks a question in English or Japanese. Before the stream starts, the workflow sets a system instruction so the assistant answers in Japanese while keeping code and quoted text intact when needed.

- ⚪ Without:
  > The same request runs with the ordinary system prompt, so the assistant may answer in the language of the latest user message or follow a different default.

### `language-auto-translate.json`

Uses `step.set.system` plus `step.set.chat_prompt_config` with `manual_prompt_template` to make a language-neutral Japanese-response preset.

- ✅ With:
  > A user writes a request in any language. The workflow wraps user messages with a prompt-template hint and sets a system prompt so the model interprets the request and answers naturally in Japanese.

- ⚪ Without:
  > The same request runs without prompt-template wrapping, so language handling depends only on the model's default behavior and the user's wording.

### `plamo3-translate.json`

Targets PLaMo 3 Translate models across the 0.8B, 2B, 8B, and 31B sizes and
their published formats. It sends request-scoped `chat_template_kwargs` for
target/source language, Japanese form, context, and directional glossary input.
Its Conversation history input defaults to Current input only, so each translation
starts without earlier messages. Use Generation parameters to follow the chat's
configured history range.
Include translation pairs sends every available completed active-branch
user/assistant pair and excludes an unanswered user message. Generation
parameters selects messages by the configured range, so it may include an
unanswered user message or end between a source and translation; choose Include
translation pairs when complete pair boundaries matter. History is not trimmed
to fit the model context, so a long request can be rejected by the runtime.

To move from an already imported version, re-import this sample, then disable
or delete the old workflow. Re-importing adds a new workflow and does not replace
the old one. The old `use_conversation_history` value is not copied into
`history_mode`; the new workflow starts with Current input only.

Automatic titles default to the fixed format made from
the Japanese translation label (U+7FFB U+8A33) and `{date}`, using the workflow
runtime's UTC date without calling a title model when the conversation uses a
PLaMo 3 Translate model. Other conversation models keep their generated title.
Choose Model-generated title to use the configured title model, or edit the
fixed format while Fixed title is selected.
See [plamo3-translate.spec-model.md](plamo3-translate.spec-model.md) for the
model-card translation semantics and prompt formats.

### `append-context-reminder.json`

Appends a reminder user message to the outgoing request so the model answers more concisely.

- ✅ With:
  > A user asks for implementation advice. The workflow appends a short reminder to call out assumptions and stay concise before the request is sent to the model.

- ⚪ Without:
  > The same request is sent without the extra reminder, so the response may include more background detail than the user wanted.

### `edit-mode-reviewer.json`

Uses a conservative setup for `message_edit` so the regenerated answer focuses on correction and fidelity.

- ✅ With:
  > A user first sends "Summarize this article in five bullets." Then they edit it to "Summarize this article in three bullets and keep technical terms intact." When they resend the edited message, this workflow lowers randomness, keeps more history, and switches the system prompt to favor precise correction over novelty.

- ⚪ Without:
  > The same user performs the same edit-and-resend flow, but this workflow is disabled. The request still triggers `before_stream_start`, but the assistant uses the ordinary settings instead of the correction-oriented setup.

### `regenerate-alt-angle.json`

Uses a more exploratory setup for `assistant_regenerate` so the next answer takes a different angle.

- ✅ With:
  > A user asks, "How can I reduce API latency?" The first answer focuses on caching. The user clicks regenerate because they want a different approach. This workflow raises variation and changes the system prompt so the next answer is more likely to discuss batching, streaming, or request shaping instead of repeating the same framing.

- ⚪ Without:
  > The same user clicks regenerate on the same answer, but this workflow is disabled. The request still triggers `before_stream_start`, but the next answer is more likely to stay close to the original framing.

### `continuation-stay-consistent.json`

Uses lower randomness and deeper history for `assistant_continue` so the answer continues smoothly.

- ✅ With:
  > A user asks for a long migration plan, and the answer stops halfway through phase 3. The user clicks continue. This workflow lowers randomness, preserves more recent context, and changes the system prompt so the continuation keeps the same structure and voice instead of restarting from the top.

- ⚪ Without:
  > The same user clicks continue at the same point, but this workflow is disabled. The request still triggers `before_stream_start`, but the continuation is more likely to drift in tone or restart the structure.

### `title-generation-concise.json`

Uses a lighter setup for `conversation_title_generate` so title generation stays short and specific.

- ✅ With:
  > After a conversation about PostgreSQL indexing problems, the app requests a generated title. This workflow reduces token budget and history depth, then applies a system prompt that favors a short title such as "PostgreSQL Index Tuning" instead of a full-sentence summary.

- ⚪ Without:
  > The same title-generation request runs while this workflow is disabled. The request still triggers `before_stream_start`, but title generation uses the ordinary chat setup instead of the concise title-focused setup.

### `auto-title-override.json`

Returns a fixed title for automatic title generation, using the workflow runtime's UTC date.

- ✅ With:
  > An automatic title request resolves to a title such as "Translation 2026-11-12" without calling the title model.
- ⚪ Without:
  > The same request uses the configured title model and its completion result.

## Notes

- All samples use English `name`, `description`, and prompt text, but the trigger conditions are language-agnostic.
- The definitions are intended as examples and can be imported, copied, and adjusted per user or team needs.
- Validate changes with `task lint:contracts:workflow`.

### `hymt3-translate.json`

Provides one translation workflow for Hy-MT3 model variants. It follows
Tencent's seven English task instructions and uses their 102 supported language
names as target-language values. The model selects the source language from the
input text. The 30B-A3B model card recommends
`top_k: -1`; this workflow sends `top_k: 0`, which is the disabled value
accepted by the local llama.cpp request contract.

Import the sample, select **Hy-MT3 Translator** for a matching model, then
choose a target language, translation task, and conversation history mode.
The default, **Current input only**, excludes saved history.
**Use Generation parameters** preserves the chat's configured history range.
**Only the previous message** selects the last saved history message; it may be
only a user or assistant message and does not promise a complete exchange.
The manual prompt template wraps each retained user message, including earlier
source messages. History is not trimmed to fit the model context, so a long
request can exceed the model's context window.

Automatic titles default to the fixed format `Translation {date}`, using the workflow
runtime's UTC date for Hy-MT3 conversations. Choose Model-generated title to use
the configured title model, or edit the fixed format while Fixed title is
selected.

Sampling overrides are defined for the 1.8B, 7B, and 30B-A3B model sizes.
Unrecognized sizes receive no sampling override and use the normal chat
generation parameters.

Check the active llama-swap model configuration before relying on the sampling
values. `filters.stripParams` can remove `top_k` or `repeat_penalty` before the
request reaches llama.cpp; sample llama-swap configurations include these keys
in strip lists. The workflow sends the typed `repetition_penalty` request value,
which the provider maps to the llama.cpp `repeat_penalty` wire key.
