# Frontend / Architecture / Contract Literals

Closed contracts crossing backend, workflow, or persistence boundaries must be
imported from generated TypeScript types/constants. Do not hand-write string
unions, arrays of allowed backend values, or duplicated runtime maps in frontend
code.

## Rule

If the backend owns the value set, the frontend imports it. If the frontend owns
the value set, keep it local and do not expose it as an API/workflow contract
without moving the source of truth.

Backend-owned closed string sets originate as Python `StrEnum`. Generated
frontend contract modules expose the runtime object and the TypeScript union
derived from that object, for example `MESSAGE_ROLE` and `MessageRole`. Feature
code imports both from `contracts.gen.ts`. It should import `types.gen.ts` only
for schema-shaped request/response objects and other open structural contracts,
not for closed string contract types.

Frontend-owned closed sets still need a single runtime owner. Define an exported
constant object plus its derived type in the owning feature/service module, and
make producers, consumers, parsers, and tests import that owner instead of
repeating the string union. Do not promote UI action names, display variants, or
lossy browser event hints into backend contracts unless the persisted/API
meaning changes.

Generated semantic brands follow the same rule. When backend or workflow
contracts expose branded identifiers, feature code should accept the generated
brand rather than a plain `string`. Runtime strings from UI state, URLs, storage,
or test data are parsed at the entry point with the generated helper, then passed
through cache keys, use cases, generated clients, and workflow commands as that
brand.

The `closed-contract-widening` checker (`CCW000`) enforces the boundary-crossing
half of this rule: it flags call/object/JSX targets where a closed-contract
value gets passed as a plain primitive and the checker can prove the target
declaration exactly. See
[Closed-Contract Widening](../../cross-cutting/closed-contract-widening/README.md)
for its supported scope and the reviewed-boundary/exemption escape hatches.

Query key factories are part of this boundary. They may produce string-shaped
runtime keys for TanStack Query, but their public factory arguments should keep
the generated identifier brand so a session, media asset, user, workflow, or
provider identifier cannot be accidentally interchanged.

## Rationale

Duplicated literals make refactors look safe while silently breaking API,
workflow, or persistence behavior. Generated values force the compiler and lint
checks to identify every call site affected by a contract change.

## Verification

Contract-literal lint checks frontend source for duplicated backend/workflow
value sets and for closed contract type imports from generated schema modules.
When it fails, change the source contract or import the generated runtime value
and derived type instead of adding local aliases. A line-level exception must
include a reason that names the boundary gap it is preserving.

Semantic-brand type tests and architecture lint own regressions where branded
contracts are widened back to `string`. Keep test fixtures explicit about the
trusted or parsed boundary they are exercising rather than normalizing casts in
production code.
