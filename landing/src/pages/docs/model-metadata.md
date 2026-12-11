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

> ⚠️ **Nothing is detected until the model has been loaded once.** llama-swap
> asks the running model server. To publish a value before the first load,
> declare it in the configuration.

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

1. Restart llama-swap after saving the configuration.
2. Load each model once if you rely on detection.
3. Reload the model list in FiloMesa and check the context window and image
   input indicator. To inspect the upstream listing, including tool support,
   run the following command with your llama-swap address.

```bash
curl -fsS 'http://<llama-swap-host>:<port>/v1/models' | jq '.data[] | {id, context_length, architecture, capabilities}'
```

## Troubleshooting model details

| Symptom | Cause and fix |
| --- | --- |
| The context window is unknown before the first load | Load the model once, or declare `capabilities.context`. |
| Values return to `?` after restarting llama-swap | Detected values are cached in llama-swap's database, which lives in memory unless `store.path` is set. Set `store.path`, or declare the values. |
| A vision model's image input indicator is missing in FiloMesa | Check whether `architecture.input_modalities` includes `image` in the upstream listing. If the server accepts images but detection misses them, include `image` in `capabilities.in` alongside its other inputs. |
| You want to verify tool support | Check for `capabilities.function_calling: true` in the upstream listing. FiloMesa's model selector has no tool indicator. If the server supports tools but detection misses them, declare `capabilities.tools: true`. |
| Family and size are `?` | They are never detected. Declare them under `metadata`. |
| An embedding model appears in the chat model list | Declare `embeddings: true` under `capabilities` so FiloMesa keeps it out of chat selection. |
| A value is old after you changed the model | Detected values are refreshed at the next load. Changing the model's `cmd`, `proxy`, or `useModelName` discards the old value immediately. |

For every field, the detection rules, and recommended generation settings, see
the [Model Metadata Reference](/docs/model-metadata-reference/).
