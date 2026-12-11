/**
 * Form-level input hints for chat parameter editors.
 *
 * Validation ranges owned by the backend contract come from CHAT_PARAM_CONSTRAINTS
 * (generated from the ChatParams domain model). The `inputMax` entries below are
 * practical widget caps for the form UI, not API constraints:
 * - max_completion_tokens: upstream limits are model-dependent, so the form caps input.
 * - n: upstream allows more (OpenAI documents up to 128); the chat UI caps choices.
 *
 * Both parameter editors (the chat parameters panel and the workflow step form)
 * consume these hints so the UI defaults and caps have a single owner.
 */
export const CHAT_PARAM_FORM_HINTS = {
  temperature: { step: 0.1, defaultValue: 1.0 },
  max_completion_tokens: { step: 1, defaultValue: 1000, inputMax: 8192 },
  top_p: { step: 0.1, defaultValue: 1.0 },
  frequency_penalty: { step: 0.1, defaultValue: 0.0 },
  presence_penalty: { step: 0.1, defaultValue: 0.0 },
  n: { step: 1, defaultValue: 1, inputMax: 5 },
  top_logprobs: { step: 1, defaultValue: 5 },
  logprobs: { defaultValue: false },
} as const;
