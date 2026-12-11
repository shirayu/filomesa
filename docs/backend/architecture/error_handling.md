# Backend / Architecture / Error Handling

Application errors are a contract, not a logging convenience. Clients receive
stable error codes and structured payloads; implementation details stay in
server logs.

## Source Of Truth

`domain/errors/codes.py` owns error codes. The HTTP error adapter owns status
mapping in `infrastructure/error_handlers.py`. Generated frontend error
response types consume the application error contract.

Chat session revision conflicts follow the same source-of-truth path:
`SESSION_REVISION_CONFLICT` is a stable application code and maps to HTTP 409.
Clients should treat it as a persisted-state conflict that requires canonical
reload/recovery, not as a validation typo or transport failure.

User workflow revision and preset-confirmation conflicts also map to HTTP 409.
The response identifies stale writes separately from an installed workflow that
has local edits requiring confirmation; neither conflict mutates the saved
workflow.

Workflow step failures use the same public error boundary. The serialized
`workflow_error_policy` property is always present and typed; it is `null` when
no policy metadata applies and contains the resolved policy when it does.

Expected application failures use `AppException`. Avoid raising framework,
provider, database, or raw Python exceptions across layer boundaries except for
documented framework control-flow cases.

## Startup Failure Contract

Startup failure reports are the safe operator contract across the application
lifecycle, standard CLI output, reload logging, and read-only diagnosis. A
report carries a closed cause category, an application error code, safe details,
and remediation actions. It never carries a credential, connection secret,
SQL, stack trace, or raw exception message.

The report keeps four independent decisions separate:

- **Cause category** names what failed, from a closed vocabulary owned by the
  startup report contract. It selects neither the admission outcome nor the
  priority of the report.
- **Expected or unexpected** describes whether the failure has a known operator
  meaning. Unexpected failures use the internal error code and receive a safe
  diagnostic identifier and exception class for correlation; they do not expose
  the exception text.
- **Fatal or degraded** describes startup admission. Fatal reports prevent the
  service from becoming ready and produce a non-zero process result. A degraded
  report permits the service to continue when its owner allows it, but remains
  visible to operators and is not converted into a success claim for the
  affected capability.
- **Primary or secondary** describes priority within one startup attempt. The
  first fatal primary report is the remediation authority. Cleanup or other
  follow-on failures are retained as secondary evidence and must not replace
  the original cause.

The report itself remains free of traceback and raw exception text. When a
startup exception is caught, the owning process also writes a separate
`startup_traceback` log field containing source frames only; it excludes
exception messages, locals, credentials, URLs, SQL, and provider payloads.
This keeps Docker logs useful for locating the failing path without turning
the operator log into a secret-bearing diagnostic channel.

These axes must not be inferred from one another: an expected failure can be
fatal, an unexpected failure can be degraded when the owning service permits
it, and a secondary report does not become primary because it was observed
later. The owner that detects a failure supplies its category, safe details,
and actions; presentation only renders the report.

Standard start renders the primary report after the lifecycle has closed and
returns failure for a fatal startup result. In reload mode, the worker owns the
report and its safe log fields; the parent only transports the worker's
non-ready result and does not recreate database or schema policy. The
`server diagnose` command aggregates read-only owner probes and may show
multiple reports. It does not apply remediation, and `/health` remains a
liveness endpoint rather than a diagnostic or readiness report.

## Layer Responsibilities

- Domain raises domain/application errors without knowing HTTP.
- Use cases translate expected application failures into `AppException` and add
  safe context.
- Infrastructure catches external/library failures and maps them to application
  errors before returning inward.
- Presentation converts `AppException` into the HTTP/SSE response contract.

The SQLAlchemy unit-of-work commit boundary classifies PostgreSQL foreign-key
integrity failures by SQLSTATE `23503`, including SQLAlchemy and driver wrapper
chains, as `DatabaseErrorCode.CONSTRAINT_VIOLATION`. Its message is safe and
does not include SQL, bind parameters, credentials, or the driver error text.
The unit of work remains the transaction owner: `__aexit__` performs the
rollback after the classified commit failure. Other `IntegrityError` values
are re-raised without this classification. Synchronous save and import routes
leave the application error to the existing presentation handler, which maps
the code to the established HTTP 409 `ErrorResponse`.

For OpenAI-compatible chat, the infrastructure adapter classifies known image-input rejection payloads and confirmed llama.cpp chat-template `reasoning_effort` rejections into the existing `FIELD_INVALID` code; see [Providers](providers.md) for the classification contract. Use cases do not inspect provider error messages; iterator failures that reach a
use case retain the existing stream lifecycle behavior.

Provider factory and adapter logs are a separate safe-diagnostics boundary.
They may retain provider identity, operation, status or error metadata, and a
safe URL projection containing only scheme, host, port, and path. URI userinfo,
query parameters, fragments, API keys, tokens, request signatures, and raw
provider payloads must not cross that boundary. The factory still passes the
configured URL and credential to the upstream client unchanged; only the log
representation is narrowed.

The unsaved provider draft-test path returns model identifiers and approved
warning codes only. Its temporary API key and upstream payload are never part
of the response, public error context, or provider diagnostics. The existing
public error mapping remains authoritative for draft-test failures.

## Client Payload Contract

Error responses expose stable machine-readable codes, a safe message, and
structured context when useful. The required-but-nullable
`workflow_error_policy` property carries workflow resolution metadata without
changing the meaning of errors outside workflow execution. They must not expose
credentials, provider request bodies, stack traces, SQL, or internal exception
strings.

For context-size failures, `context` may include provider-neutral `prompt_length` and `context_limit` (tokens),
only when the upstream returns them as structured positive integers; see
[Streaming Failure and Cleanup](providers/streaming-failures.md#context-overflow-diagnostics).

Every public HTTP error and streaming terminal error also carries a required
`error_id`. This identifies one occurrence and is distinct from `error_code`,
which identifies the error kind. When the request owns an existing
`request_correlation_id`, `action_id`, or persisted `session_id`, those opaque
identities are copied into the same occurrence context; missing identities stay
omitted rather than being fabricated. The context is created once at the first
public error boundary and is reused by the response, SSE terminal frame, and
relevant logs.

Development diagnostics are an optional `debug` object. It is emitted only when
the server-side `environment` is exactly `development` and
`error_debug_details_enabled` is true. Its fields are allowlisted
(`exception_type`, `message`, `stack`, `source_location`, `operation`,
`resource_identity`, provider status/code, validation path, and stream phase).
`message` and `stack` carry the exception's own text verbatim in this
development-only path; credentials or tokens that happen to appear inside an
exception message are exposed only under this explicit development gate.
`source_location`, `operation`, `resource_identity`, and `provider_code` pass
through a character-allowlist check for response/log structural safety, not
for secrecy. Validation input, request bodies, and provider payloads are
discarded before this boundary and are never public response data, in any
environment. Unknown or non-development environments fail closed.

Validation errors should be normalized into the same client-facing error shape
instead of leaking framework-native payloads whose structure may change.
Validation details contain only error type, message, and location; framework
`input` values are not retained.

## Streaming Errors

SSE streaming failures need a structured terminal error event using the
generated error response contract. Provider streaming adapters must distinguish
provider timeouts, malformed upstream chunks, cancellation, and application
policy failures enough for logs and tests to diagnose the root cause.

For send and continuation streams, the presentation-owned stream adapter also
handles `AppException` raised after the response has started. It uses the
existing streaming error serializer, emits one `StreamingErrorData` frame and
one `[DONE]`, and leaves provider-generated frames unchanged. Because the HTTP
response is already committed, this path never changes its status code.

The stream serializer derives the error type from the application code; see [Provider Streaming Contract](providers/streaming-contract.md) for the image-input `validation_error` type.

## Workflow Error Metadata

Workflow errors may carry policy metadata that helps the frontend decide whether
to continue, stop, or surface a repair path. That metadata is part of the
required-but-nullable public response contract: the domain serializer owns the
wire value, the presentation schema owns OpenAPI exposure, and generated
frontend types consume the same nested vocabulary.

## Verification

Error-code coverage, HTTP mapping, and generated frontend synchronization are
machine checked. Every error code and category also needs a user-facing
message under the same key in each frontend locale `error.json`; the error-code
contract check (`lint:contracts:error-codes`) fails when a code has no locale
entry and only warns about locale entries without a code. When adding or renaming an error code,
update the source of truth, add or rename the locale keys, regenerate artifacts
when needed, and run the targeted contract check.
Startup report vocabulary, redaction, transport, and standard/reload output are
owned by the startup contract tests. Keep this document focused on the
cross-owner contract rather than copying their exhaustive scenario matrix.
