# Chat Sampling Parameters

`top_k` and `repetition_penalty` are typed request and generation snapshot
fields. `top_k=0` means disabled top-k sampling for llama.cpp-compatible servers.

The OpenAI SDK does not declare these sampling extensions as keyword arguments,
so the provider adapter sends them through `extra_body`, merged with
request-scoped `chat_template_kwargs`. The adapter selects the repetition wire
key from `ProviderType`: `llama_swap` and `llama_cpp` use `repeat_penalty`, while
`openai_compatible` keeps `repetition_penalty`.

These fields are not part of the composer's closed `ChatParameterKey` vocabulary.
