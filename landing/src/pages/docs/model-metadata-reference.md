---
layout: ../../layouts/DocsLayout.astro
pageTitle: Model Metadata Reference
description: Detection rules and configuration fields for llama-swap model details in FiloMesa.
---

# Model Metadata Reference

Use this page for detection rules and every configuration field. To set up
model details, see [Show Model Details with llama-swap](/docs/model-metadata/).

## Detection

llama-swap asks the running model server for what it supports, so nothing is
detected before a model has been loaded once.

| Information | `llama-server` | vLLM |
| --- | --- | --- |
| Context window | ✅ One generation slot | ✅ From the model list |
| Image and audio input | ⚠️ Only if a projector is loaded | ✍️ Declare |
| Tools | ⚠️ Only if the chat template supports tool calls | ✍️ Declare |
| Embeddings | ✍️ Declare | ✍️ Declare |
| Reranker | ✍️ Declare | ✍️ Declare |
| Model family and size | ✍️ Declare | ✍️ Declare |
| Recommended generation settings | ✍️ Declare | ✍️ Declare |

✅ detected after the first load · ⚠️ detected after the first load, only under
the stated condition · ✍️ always declared by you

How detection behaves:

- Other servers have their own detection rules. For example, Halogen reports
  image input and tool support through its `/health` endpoint.
- It runs each time a model becomes ready, and llama-swap caches the result, so
  the values are still served after the model is unloaded. The cache lives in
  memory unless `store.path` is set, so a restart empties it.
- Detection fills fields that are omitted or set to `false`, `0`, or an empty
  list. For example, a model detected as tool-capable still advertises tools
  with `tools: false`. To publish only the capabilities you declare, set
  `capabilities.disableAuto: true` for that model.
- llama-swap does not read `--ctx-size` or `-c` from the model's `cmd`.
- If the server exposes no capability information that llama-swap can read,
  declare its capabilities manually.
- Older `llama-server` builds report no tool support.

## `capabilities` fields

| Field | Meaning |
| --- | --- |
| `in` | Input modalities: `text`, `image`, `audio`, `video` |
| `out` | Output modalities: `text`, `image`, `audio`, `video`, `decisions` |
| `tools` | Advertises tool support as `capabilities.function_calling` in llama-swap's model list |
| `embeddings` | An embedding model; FiloMesa keeps it out of chat selection |
| `reranker` | The model supports reranking |
| `context` | The context window, shown as the model's context length |
| `disableAuto` | Turn off detection and use only what you declare |

## `metadata` fields

The keys must be exactly these names, and the values must be scalars. Without
them the field stays unknown (`?`).

| Key | Value |
| --- | --- |
| `model_family` | A non-blank string |
| `estimated_vram_bytes` | A positive number of bytes |
| `file_size_bytes` | A positive number of bytes |

### Recommended generation settings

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

## Other model sources

A provider of the llama-swap type does not use the LiteLLM catalog. The catalog
and its **Catalog fetch URL** setting apply only to providers of the
OpenAI-compatible type, which they use for an input limit and a fallback for
capabilities.
