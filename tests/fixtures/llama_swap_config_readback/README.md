# llama-swap config readback contract fixtures

These hand-authored fixtures record the llama-swap wire contract that the
readback client consumes. They are independent of the client parser and keep
the upstream version and source commit beside each request/response shape.

`manifest.json` is the contract inventory. The version-specific files contain
representative JSON-RPC requests, redacted YAML tool results, literal expected
readback semantics, and failure cases. The readback client consumes these fixtures when
the transport and parser are implemented.

The fixtures deliberately use `<provider-api-key>` as a placeholder. A real
credential must never be committed or included in logs, public responses, or
generated frontend artifacts.
