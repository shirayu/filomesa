---
layout: ../../layouts/DocsLayout.astro
pageTitle: llama-swap Model Metadata
---

# llama-swap Model Metadata

To show model family, size, capabilities, and the full context window in FiloMesa, add metadata directly under each llama-swap model. Do not add an extra
`llamaswap:` nesting level; llama-swap adds that wrapper in its `/v1/models`
response.

```yaml
models:
  "gemma-4-12b":
    model: "./models/gemma-4-12b.gguf"
    metadata:
      model_family: "gemma-4"
      estimated_vram_bytes: 13314301133
      file_size_bytes: 12762558464
    capabilities:
      in: [text]
      out: [text]
      tools: true
      context: 32768
```

Use the model's actual maximum context length for `capabilities.context`, not
an arbitrary larger value. llama-swap exposes this as `context_length`; FiloMesa uses it as the model's context window. After changing the configuration,
restart llama-swap and reload the model list.

Without `metadata.model_family`, `metadata.estimated_vram_bytes`, or
`metadata.file_size_bytes`, the corresponding fields remain unknown (`?`). The
model attribute values must be scalar values, and the model attribute keys must
be exactly `model_family`, `estimated_vram_bytes`, and `file_size_bytes`.
Additional `recommended_<parameter>` scalar keys may be specified to publish
composer generation recommendations.

To publish a recommended default for a composer generation parameter, add
`recommended_<parameter>` scalar keys under `metadata`, using the same
`temperature`, `top_p`, `frequency_penalty`, `presence_penalty`,
`max_completion_tokens`, or `seed` names FiloMesa exposes:

```yaml
models:
  "gemma-4-12b":
    model: "./models/gemma-4-12b.gguf"
    metadata:
      recommended_temperature: 0.7
      recommended_top_p: 0.9
```

Each `recommended_*` key is optional and validated independently; an
out-of-range or wrong-typed value is dropped without affecting the others or
failing model discovery.
