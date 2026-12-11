# Runtime Contract Version

The durable settlement runtime is version-fenced at public route entry. The
fence prevents old clients from reaching body parsing, provider validation, or
protected database transactions with a retired request shape.

## Version Value

The runtime contract version is a closed numeric vocabulary whose only current
value is `1`. JSON payloads (Version Information, `expected_version` in the
mismatch error) carry it as a JSON number. The HTTP header is a string by
transport, so senders and the fence use the decimal string of the same number
(`"1"`). Previous string values such as `chat-runtime-v1` are not accepted.

## Fence

Fenced runtime routes require `X-Runtime-Contract-Version`. The route wrapper
checks the header after method and path match and before body deserialization,
request schema validation, auth-sensitive runtime work, runtime-history reads,
provider validation, or protected database transactions.

A missing or mismatched version fails with the typed runtime-version mismatch
error. The response carries the expected public version identity and
`upgrade_required=true`. It does not reveal credentials, session ownership, or
protected state.

The endpoint inventory is a checked fixture, not a documentation table. Public
routes with runtime history or protected mutation authority must be represented
there before the production route can be accepted. The owning check compares
inventory rows and route registration in both directions.

The admin user deletion route is a protected-mutation inventory entry. It keeps
its existing HTTP shape and authorization behavior, but requires the current
runtime contract version header before authentication-sensitive work or database
effects. A missing or mismatched header receives the typed 409 upgrade-required
handoff.

## Client Handoff

The frontend adapter preserves version mismatch as an upgrade-required terminal
handoff. That handoff closes the persisted mutation gate for the affected app
runtime and is deduped by expected version. It is not a signal to retry with a
guessed schema, apply display-query state, or downgrade to a portable document
shape.

The CLI sends the same header on requests and turns mismatch into an
upgrade-required command failure naming the server's expected version. It exits
nonzero and requires an operator upgrade. CLI code must not convert old request
bodies, omit the header for retry, or silently continue with read-only results
when the command asked for a runtime-fenced operation.

Portable export and import versions remain separate from the runtime contract
version. Import is still a protected mutation and therefore requires the
runtime header, but the portable document version is not inferred from it.

## Source Of Truth

Generated clients, route registration checks, and the endpoint inventory own
the current route set and expected version value. This page owns the stable
compatibility rule: mismatch is an explicit upgrade handoff before runtime
effects, never a fallback path.
