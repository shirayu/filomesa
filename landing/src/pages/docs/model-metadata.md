---
layout: ../../layouts/DocsLayout.astro
pageTitle: Show Model Details with llama-swap
description: Make FiloMesa show capabilities, context window, family, and size for llama-swap models.
---

# Show Model Details with llama-swap

FiloMesa shows each model's capabilities, context window, family, and size in
the model selector. It reads them from llama-swap's `/v1/models` response.
llama-swap detects some of these values itself; you declare the rest in the
llama-swap configuration.

> ⏳ **Nothing is detected until the model has been loaded once.** llama-swap
> asks the running model server, so a model that has never been loaded shows
> `?` for every detected value. To show a value before the first load, declare
> it in the configuration.

## Recommended setup

Declare what you want shown, and let llama-swap detect the rest after the first
load. Both blocks are optional; keep only the lines you need.

```yaml
models:
  "gemma-4-12b":
    model: "./models/gemma-4-12b.gguf"
    capabilities:
      in: [text, image]
      out: [text]
      tools: true
      context: 32768
    metadata:
      model_family: "gemma-4"
      estimated_vram_bytes: 13314301133
      file_size_bytes: 12762558464
```

| Block | What it controls |
| --- | --- |
| `capabilities` | Image and audio input, tools, embeddings, and the context window |
| `metadata` | Model family, size, and recommended generation settings |

Put `metadata` directly under the model. Do not add a `llamaswap:` level;
llama-swap adds that wrapper in its response.

Use the model's actual maximum context length for `capabilities.context`, not an
arbitrary larger value. A detected context window is the size of one generation
slot as the server was started, so declare `context` if you want a different
value shown.

## Apply and check

1. Restart llama-swap, then reload the model list in FiloMesa.
2. Load each model once if you rely on detection.
3. Check what llama-swap reports:

```bash
curl -s http://<llama-swap-host>:<port>/v1/models | jq '.data[] | {id, context_length, capabilities}'
```

## If a value shows `?`

| Symptom | Cause and fix |
| --- | --- |
| Every detected value is `?` | The model has never been loaded. Load it once, or declare the value. |
| Values return to `?` after restarting llama-swap | Detected values are cached in llama-swap's database, which lives in memory unless `store.path` is set. Set `store.path`, or declare the values. |
| Image input or tools are missing | Detection is conditional. See the [detection table](/docs/model-metadata-reference/#detection). Declare them under `capabilities`. |
| Only the context window is detected | The server is not `llama-server`. Declare the other capabilities. |
| Family and size are `?` | They are never detected. Declare them under `metadata`. |
| An embedding model appears in the chat model list | Declare `embeddings: true` under `capabilities` so FiloMesa keeps it out of chat selection. |
| A value is old after you changed the model | Detected values are refreshed at the next load. Changing the model's `cmd`, `proxy`, or `useModelName` discards the old value immediately. |

For every field, the detection rules, and recommended generation settings, see
the [Model Metadata Reference](/docs/model-metadata-reference/).
