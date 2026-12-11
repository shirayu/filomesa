# PLaMo 3 Translate GGUF Model Specification

This document records the translation behavior documented by the four Preferred Networks (PFN) GGUF model cards:

- [PLaMo 3 Translate 0.8B GGUF](https://huggingface.co/pfnet/plamo-3-translate-0.8b-GGUF)
- [PLaMo 3 Translate 2B GGUF](https://huggingface.co/pfnet/plamo-3-translate-2b-GGUF)
- [PLaMo 3 Translate 8B GGUF](https://huggingface.co/pfnet/plamo-3-translate-8b-GGUF)
- [PLaMo 3 Translate 31B GGUF](https://huggingface.co/pfnet/plamo-3-translate-31b-GGUF)

The four sizes share the translation interface and prompt rules below. Their model capacity, file size, and quantization choices differ; those differences do not change the documented translation option names or semantics.

## Translation Direction

The model is translation-specialized. For ordinary Chat Completions requests, the final `user` message contains the source text to translate. The chat template converts the messages and translation options into PFML3, the model's structured translation prompt format.

If `target_lang` is omitted, the current template detects whether the source is Japanese or English and translates it into the other language. `target_lang=auto` explicitly requests this Japanese/English switching behavior. This automatic direction is intended only for Japanese and English. For source text in any other language, specify `target_lang`; for example, use `target_lang=ja` to translate Chinese into Japanese.

When `target_lang` is a concrete language rather than `auto`, that direction applies to the whole request, including translation history: all source texts use the same `source_lang`, and all translations use the same `target_lang`. With omitted `target_lang` or `target_lang=auto`, each source text is translated to the other language in the Japanese/English pair, so history can contain both directions.

When `source_lang` is omitted, the model detects the source language. An explicit `source_lang` must be a concrete supported language and requires a concrete `target_lang` (not `auto`).

## Supported Languages

The cards document 53 supported languages. Simplified and Traditional Chinese are separate codes:

| Language | Code | Language | Code |
| --- | --- | --- | --- |
| Japanese | `ja` | English | `en` |
| Chinese (Simplified) | `zh-hans` | Chinese (Traditional) | `zh-hant` |
| Korean | `ko` | Arabic | `ar` |
| Azerbaijani | `az` | Belarusian | `be` |
| Bulgarian | `bg` | Bengali | `bn` |
| Catalan | `ca` | Cebuano | `ceb` |
| German | `de` | Spanish | `es` |
| Estonian | `et` | Basque | `eu` |
| Persian | `fa` | French | `fr` |
| Gujarati | `gu` | Hebrew | `he` |
| Hindi | `hi` | Croatian | `hr` |
| Hungarian | `hu` | Armenian | `hy` |
| Indonesian | `id` | Italian | `it` |
| Javanese | `jv` | Georgian | `ka` |
| Kazakh | `kk` | Khmer | `km` |
| Lithuanian | `lt` | Latvian | `lv` |
| Malayalam | `ml` | Marathi | `mr` |
| Malay | `ms` | Burmese | `my` |
| Nepali | `ne` | Dutch | `nl` |
| Punjabi | `pa` | Polish | `pl` |
| Russian | `ru` | Sinhala | `si` |
| Slovak | `sk` | Slovenian | `sl` |
| Serbian | `sr` | Swahili | `sw` |
| Tamil | `ta` | Telugu | `te` |
| Thai | `th` | Tagalog | `tl` |
| Urdu | `ur` | Uzbek | `uz` |
| Vietnamese | `vi` | | |

## Translation Options

The Chat Completions API accepts translation options in `chat_template_kwargs`:

- `target_lang`: target language code, or `auto` for Japanese/English switching.
- `source_lang`: optional source language code. It must be used with a concrete `target_lang`.
- `form`: Japanese output style: `plain` (plain style) or `polite` (polite style). It is valid only with `target_lang=ja`.
- `context`: surrounding text or situation that helps disambiguate the source.
- `glossary`: a list of directional `{"source": ..., "target": ...}` term mappings.

For the Python OpenAI client, the model-card examples put these under `extra_body={"chat_template_kwargs": {...}}`; `extra_body` is the SDK mechanism for forwarding fields not defined by the SDK. In the JSON request body itself, the field is `chat_template_kwargs`. The application adapter owns this SDK translation; workflow definitions use the application field `provider_request_options`.

If a client cannot send `chat_template_kwargs`, the GGUF chat template also recognizes options in a leading `system` message. Its first line must be exactly `[plamo-translate]`. Put one `key=value` setting on each following line. `target_lang`, `source_lang`, and `form` may instead follow the marker on the first line, separated by spaces. Do not put spaces around `=`. Only `glossary` can be repeated.

For example, this system-message form requests Japanese-to-Simplified-Chinese translation:

```text
[plamo-translate]
source_lang=ja
target_lang=zh-hans
glossary=dashboard => admin panel
```

Glossary entries use `glossary=source term => target term`; spaces around `=>` are optional. Each entry is directional and is passed as written, including in automatic Japanese/English switching. Write entries in the direction expected for the translation. A `---` line ends the option section; all following system-message text is treated as `context`. A system message that does not begin with `[plamo-translate]` is treated entirely as context. If the same option appears in both `chat_template_kwargs` and the system message, `chat_template_kwargs` wins.

ASCII letter case is ignored in option names and in `target_lang`, `source_lang`, and `form` values. The marker `[plamo-translate]` itself must be written exactly as shown.

## Translation History

To use earlier translations as reference, send completed source/translation pairs as alternating `user` and `assistant` messages, followed by the current source in the final `user` message. Only that final `user` message is translated. The model does not retain history between API requests; include the pairs needed for each request. History consumes context length.

The PLaMo workflow sample offers three history modes. `generation_parameters` is the default and preserves the common history range, including its message-count behavior. That range selects messages rather than completed translation pairs, so it can include an unanswered `user` message or end between a source and its translation. Choose `translation_pairs` when complete source/translation boundaries matter; it sends all available completed active-branch pairs and excludes an unanswered user message. `current_input_only` sends no earlier messages.

The sample does not estimate token usage or trim history to fit a limit in any mode. A request that exceeds the runtime context limit is rejected and reported as a stream error.

When using the normal chat template, history can help preserve prior terminology and style. For a concrete target, the source and target direction applies across all pairs. Under omitted or `auto` target selection, Japanese/English direction can vary by source text.

## PFML3 Direct Prompting

Applications can bypass the chat-template option interface and send a complete PFML3 prompt to the Completions API. Its essential structure is:

```text
<|plamo:tag|>dataset<|plamo:msg|>translation
<|plamo:tag|>input<|plamo:msg|>Source text
<|plamo:tag|>output<|plamo:key|>lang<|plamo:val|>ja<|plamo:msg|>
```

The last `<|plamo:msg|>` opens the generated translation. Do not add a leading `<|plamo:bos|>` when using the documented llama.cpp flow; the template supplies it. The model-card examples stop generation on `<|plamo:tag|>` or `<|plamo:bos|>`.

In this format, add optional `context` and then `glossary` elements between `dataset` and `input`. For prior translation history, put `context` immediately after `dataset`, then the completed `input`/`output` pairs, then the glossary immediately before the current `input`. The current source language is represented in the `input` element and the target in the `output` element. `form` is an `output` attribute and is only documented for Japanese output. PFML3 must be constructed as a single token-delimited prompt; the line breaks above are for readability, not required prompt separators.

If the final `user` message in a Chat Completions request begins exactly with `<|plamo:tag|>dataset<|plamo:msg|>translation`, the chat template passes that message through unchanged. In this mode it ignores system messages, previous turns, and `chat_template_kwargs`. Include all required context, glossary, and history in the PFML3 prompt itself, and send the complete prompt each time. Do not prepend whitespace or code fences, and do not append a newline after the final output `<|plamo:msg|>`.

## Length and Quantization

The model cards report a training maximum of 32,768 tokens for the combined input and output. Runtime context limits can be lower; fit source text, history, context, glossary, and generated translation within both limits. Split longer material as needed. The workflow sample does not estimate tokens or automatically shorten the request, so an over-limit request is rejected by the runtime and reported as a stream error.

GGUF quantization affects translation accuracy as well as file size. The cards report that Q2_K has lower scores on some evaluation metrics, while other listed formats remain close to the same-size BF16 reference. Choose the quantization with the runtime's memory and quality needs in mind.

## Template-Version Note

The GGUF cards document a behavior change dated 2026-11-08. Before that change, omitting `target_lang` translated into Japanese. Current templates use Japanese/English automatic switching when it is omitted. To preserve the earlier Japanese-target default, explicitly set `target_lang=ja`. GGUF files downloaded before the change must be downloaded again to get the updated template; the cards also instruct users to start a new chat after updating or changing the chat settings.
