# Cross-Cutting / Semantic Types

This page records the repository-wide policy for policy-covered identifiers
and byte-size-like values crossing boundaries. See
[Development](development.md) for the surrounding change, review, and
documentation policy this page was split from.

## Policy

Policy-covered IDs and byte-size-like values should not cross boundaries as
plain primitives. Use configured backend semantic types and generated frontend
brands so refactors and validation failures are visible.

The backend semantic type configuration and domain value objects own the meaning
of policy-covered identifiers. Transport values may still serialize as strings,
such as path parameters or credential claims, but parsing and serialization belong at
that boundary. Domain-facing models, use cases, repositories, cache key
factories, and workflow commands should receive the semantic type or generated
brand after the boundary has parsed the raw value.

Test helpers, fakes, stubs, and fixtures that stand in for domain-facing
boundaries follow the same rule. Test case bodies may still build local wire
values or fixture inputs, but shared test infrastructure should preserve
semantic types once a value represents a policy-covered domain identifier or
unit.

Cast ownership is split by intent. Test builders, factories, fakes, and stubs
own semantic test values; production validation or narrowing boundaries own
their explicit boundary casts; and the language-specific cast policy owns
reviewed allowed categories and forbidden live targets.

Frontend code consumes generated brands and parser helpers for backend-owned
identifiers. Do not create local brand aliases or recover type information with
unreviewed casts at ordinary call sites. If a runtime value enters from a UI,
URL, storage, or test fixture, parse it at that entry point and pass the brand
through the feature code that depends on it.

Once a policy-covered value enters frontend code as a generated brand, preserve
it through hooks, components, and intermediate props until the presentation
boundary. Convert it to a primitive only for display text or an explicitly
untyped integration; document any other local widening at its boundary.

Generic field names are not always one contract. For example,
`TextAttachmentFilename` protects the inline text attachment `filename` field,
while media upload originals and download labels keep separate filename
contracts with different ownership and validation rules.

Do not introduce broad semantic types such as generic URL, path, filename,
token, secret, or model ID aliases. Those names cover unrelated contracts:
provider endpoints, route paths, filesystem paths, object-storage keys,
user-facing labels, redacted credentials, and upstream-owned identifiers have
different owners and validation rules. Prefer the narrow owner contract,
generated enum/value set, parser, redaction policy, or storage helper that makes
the specific boundary visible.

When a contract cannot share one executable source of truth across runtimes,
add a focused drift test or lint check that owns the comparison. Comments may
explain why the boundary exists, but they must not be the only mechanism keeping
Python models, generated artifacts, TypeScript helpers, or external schema
snapshots in sync.

See [Closed-Contract Widening](closed-contract-widening/README.md) for the related
frontend checker that catches a closed-contract brand or closed string type
silently widening to a plain primitive at a supported assignment, return,
call, object, or JSX destination. It is a separate contract from the policy on
this page: this page owns how policy-covered values should cross boundaries,
that page owns what the `CCW000` checker can and cannot prove about widening in
frontend code.

## Unit Naming Convention

Fields whose meaning depends on a unit carry that unit as a name suffix so the
unit is visible without reading documentation or call sites. `_seconds` marks
duration values matched by the `DurationSeconds` category; `_ms` marks
duration values matched by the `DurationMilliseconds` category; `_bytes` marks
size values matched by the `ByteSize` category. A field's suffix and its
matched category must agree: renaming a duration field between seconds and
milliseconds is a wire-contract change, not a display change, and needs the
same call-site and generated-artifact updates as any other semantic type
migration.

Frontend timing code may still use `DurationMilliseconds` where a browser API
requires milliseconds even when the value originated as a `DurationSeconds`
wire field; that conversion must happen explicitly at the boundary rather than
by widening the brand.

The registered field names, matcher patterns, and unit categories are
reviewed policy, not documentation. Read them from
`config/policy/semantic-types.json`, not from a table in this page.

## Registration Vs Exemption

Register a category when a value's identity or unit meaning must stay
consistent across two or more of: API boundary, event payload, persistence,
workflow contract, or frontend state. Registration is the default for values
that already cross a boundary this way; the free-text exemption path is for
values that do not, not a way to defer registration for convenience.

Do not register a broad, cross-cutting name such as a generic URL, path,
filename, token, secret, or model ID alias. A narrow owner contract, generated
enum or value set, parser, redaction policy, or storage helper stays scoped to
one boundary's actual owner instead of forcing unrelated contracts to share a
category. `generate_frontend_brand` should stay `false` for identifiers that
are runtime-diagnostic or definition-local vocabulary rather than a
frontend-submitted lookup key, route parameter, or persisted browser-state
reference; each such category records the reconsideration trigger in its
`decision_notes` so the boundary can be revisited without re-deriving the
reasoning.

## Checker Known Limitations And Ownership Split

The semantic-type checkers verify syntactic constructs: annotated
declarations, generated `parse*`/`trusted*` call sites, and casts whose
declared target type resolves to a generated brand. They do not perform
data-flow analysis. The following stay open review responsibilities rather
than checker-owned
guarantees:

- **Value flow**: a value that passes through an intermediate unannotated
  variable, a third-party function, or a `cast()` before reaching a
  boundary is not tracked back to its origin.
- **Dict literals and untyped payloads**: identifiers carried inside a
  `dict[str, Any]`-shaped payload are not visible to the checker; only
  annotated fields and parameters are.
- **Return types**: a function's return type is not checked against the
  semantic type its callers expect; a policy-covered value returned as a
  plain primitive is only caught if a caller's own assignment or call site is
  checked.

Code review owns these cases: when a change introduces or moves a
policy-covered value through a path a checker cannot see, review is the
mechanism that must catch a widened or bypassed contract, not a future
checker rule assumed to exist.

## Free-Text Exemption Is Not A Fact-Verifying Oracle

Exemption entries record a free-text reason chosen by the author. Matching an
exemption's name or pattern only proves that a value is exempt from a specific
checker rule; it does not verify that the reason text is factually accurate
about the value's runtime behavior (for example, whether it actually crosses
a boundary). Treat exemption reasons as author-asserted claims that review must
sanity-check against the code, not as machine-verified facts.

The current set of exempted identifiers and their reasons live in the
semantic-type policy and lint audit output, not in this page.
