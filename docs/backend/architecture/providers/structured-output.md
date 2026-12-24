# Structured Output (`response_format`)

`ChatParams.response_format` is sent to the provider as-is on every streaming and
non-streaming path. The payload builder copies the value without conversion or
completion, and `chat_params` wins over a same-named key in request `options`.
Unset means the key is absent, so requests without it are unchanged.

Recorded generation requests keep the full `ChatParams`, so the stored
`response_format` equals what was sent.

## Validation

- The SDK type rejects strings and unknown `type` values.
- `ChatParams` additionally rejects `json_schema` without `schema`, because a
  schema-less request would silently run unconstrained on llama.cpp.
- The schema is checked for common structural errors before it reaches the
  provider: schema `type` values must use the JSON Schema type vocabulary, and
  schemas under `properties`, `items`, and `anyOf` are checked recursively.
  This is not full JSON Schema meta-schema validation; other keywords and
  provider-specific constraints remain the provider's responsibility. `strict`
  is not handled and is ignored by llama.cpp. No provider or model capability
  gate exists.

## Continuation

Continuing an assistant message is rejected with `ValidationErrorCode.FIELD_INVALID`
when the effective params (composer values plus workflow patch) or the source
message's recorded `generation_request.chat_params` use `json_object` or
`json_schema`. Grammar constraints apply only to newly generated tokens and cannot
resume mid-document. `text`, unset, and messages without a generation record
(for example imports) remain continuable. The backend owns this decision; frontend
disabling is only a convenience.

## Compatibility

Before this contract, streaming silently dropped `response_format`. API callers and
workflow `step.set.chat_params` that already set it now take effect.
