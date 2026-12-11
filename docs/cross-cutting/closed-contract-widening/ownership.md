# Ownership

## Cross-runtime vocabulary

CCW's classification vocabulary (scope-tier classification, target-rejection
reasons, boundary-metadata-unavailable reasons, the exemption tag) follows the
repository's general rule for closed vocabularies: Python `StrEnum` is the
source of truth and generates the TypeScript contract artifact. Changing this
vocabulary means changing the Python source and regenerating, not editing the
generated TypeScript values or introducing another local vocabulary.

This generated artifact is separate from `config/policy/semantic-types.json`
and its generated TypeScript counterpart; CCW's vocabulary does not reuse the
semantic-identifier policy pipeline, because CCW's classification questions
(is this provenance trusted? is this boundary exact?) are a different contract
from semantic-types' boundary-crossing policy.

## Source identity and scan boundary

CCW recognizes a source by its owned generated symbol identity, not by a type's
display name or structural resemblance. Closed string contracts come from the
exported type and runtime-constant identities in the generated API and workflow
contract modules. Semantic brands come from the exported type identities in
the generated semantic-types module. An import alias, union, or intersection
continues to count when it preserves one of those registered symbols.

A locally declared literal union or brand with the same shape is not a CCW
source. Local lookalikes are not a substitute for the generated owner contract,
and adding name-based or display-string fallback detection would weaken the
identity guarantee.

For JSX props specifically, this same declaration-provenance principle
determines the component declaration identity used by boundary matching; it
is not object-property owner/leaf proof. See
[Extraction Rules](extraction-rules.md#object-property-slots-and-jsx-identity)
for how the component declaration is resolved through alias unwrapping.

The usage scan applies to production source under `frontend/src`. Generated
API/workflow contract directories supply source identities but are not scanned
as usage sites; fixtures, tests, and declaration files are excluded as well.
The shared scan filter and its tests own the exhaustive path rules. This page
owns the stable distinction: generated modules establish contract identity,
while ordinary production modules are where CCW looks for widening uses.

## Acceptance ownership

The runtime vocabulary, actual TypeScript inventory, independent Python
required-scenario oracle, and executable TypeScript fixture oracles have
different owners. [Acceptance Contract](acceptance.md) defines those layers,
how every stage consumes its expectations, and how a scope change returns to
the owning contract. This page owns operational policy rather than repeating
that acceptance machinery.

## Reviewed boundaries and the exemption tag

Two escape hatches exist for confirmed non-bugs, and they are not
interchangeable:

- A **reviewed boundary registry** entry
  (`config/policy/closed-contract-widening.json`) marks a specific
  call/object/JSX target as an intentionally reviewed parse/serialize/I/O
  boundary, so CCW stops flagging that exact target going forward. This is
  the right mechanism for a boundary that is *structurally* always safe to
  cross -- the same target, reviewed once.
- The **`closed-contract-boundary-exempt`** comment tag suppresses one
  specific, otherwise-reported expression. It is a decision overlay on top of
  an already-emitted finding, not a way to manufacture one -- it never applies
  to code CCW was not already going to report, and it is a separate
  vocabulary from semantic-types' primitive exemptions
  (`primitive-type-exempt` does not suppress `CCW000`).

### Registry lifecycle

A registry entry reviews a target capability, not one source contract. Once a
function parameter, object property, or JSX prop is registered, every CCW
source reaching that exact target can be suppressed. Registration is therefore
appropriate only when the target is structurally always a parse, serialization,
I/O, or defense-in-depth validation boundary. It is not a broad allowlist for a
currently convenient call site.

Selector identity combines a canonical POSIX repository-relative source path
with the declaration fields required by its boundary kind. Every selector must
resolve to exactly one declaration capability. No match is stale; multiple
matches are ambiguous; duplicate selector identities and selectors resolving
to the same capability are configuration errors. The config and its validator
own the complete selector field schema rather than this page duplicating it.

Registry resolution is atomic. If any selector is stale, ambiguous, or
duplicated, CCW does not publish a partial registry that could suppress only
the entries that happened to resolve. Renaming, moving, or deleting a reviewed
declaration is therefore a compatibility-relevant change: the selector must be
updated in the same change or the CCW config quality gate fails.

### Local exemption directive

The exemption tag is Python-owned closed vocabulary and is present in the
generated TypeScript contract. Its canonical source form is:

```ts
// lint: closed-contract-boundary-exempt - <reason>
```

The directive grammar recognizes only the exact generated token inside a real
line-comment range. Block comments are not directives, even when they fit on
one line. The reason must satisfy the reason policy in
`config/policy/closed-contract-widening.json`. A recognized directive whose
reason is missing or invalid produces `CCW001`; so does a valid directive that
is unused or misplaced. Unlike the configured `CCW000` message, these
`CCW001` meanings are fixed by the checker.

Text that merely resembles the directive is not a recognized directive. This
includes a misspelled tag, a prefix/suffix variant, and the exact text inside a
string, template literal, JSX text, or block comment. Such text does not
produce `CCW001` by itself and does not suppress a widening; an otherwise
reportable expression therefore still produces `CCW000`.

Because the exemption comment must attach to the same statement as the
reported expression, code that widens a value at a sub-expression may need to
be hoisted to a named statement first so the exemption has something to
attach to.

## Responding to `CCW000`

Resolve a finding at the narrowest owner boundary that preserves the contract:

1. For ordinary domain-facing flow, change the plain-primitive target to the
   generated closed-contract type or semantic brand and keep that type through
   downstream code.
2. If the target itself is permanently a parse, serialization, I/O, or
   defense-in-depth validation capability, register its exact selector as a
   reviewed boundary.
3. Use a reasoned local exemption only when the target is not structurally safe
   for every caller but this one expression has a legitimate reason to widen.

Do not use a registry entry as a broad substitute for local review, or repeat
local exemptions where one structural reviewed boundary owns the decision. A
silent future, unsupported, metadata-unavailable, or unscanned case is unproven;
silence is not a fourth remediation option.

## When scope gets reconsidered

`future_rejection` and `metadata_unavailable` are conservative starting
points, not permanent limits (see [Why CCW Exists](why.md) for why the
starting point is conservative in the first place). They get reconsidered
when:

- repository code repeatedly reaches for the same exemption reason, which
  signals the "future support" boundary is costing more than it's protecting
  against, or
- a legitimate parse/serialize/I/O boundary keeps failing to qualify for the
  reviewed boundary registry because its metadata stays unavailable (for
  example, an ambiguous overload that a real boundary happens to go through).

Widening the trusted scope in response is a considered change to the
checker's inventory and generated vocabulary, not something that should
happen as an incidental side effect of unrelated refactoring. Promoting a
scenario into supported scope can add `CCW000` findings to existing frontend
code. Expanding trusted target origins, recognized source identities, or the
production scan boundary has the same compatibility risk.

Make such changes contract-first using the freeze and change route in
[Acceptance Contract](acceptance.md). If cross-runtime vocabulary or the
generated scope reference changes, update its source of truth and regenerate
the derived artifact rather than editing it directly. Resolve newly exposed
findings with the typed target, reviewed-boundary, or local-exemption choices
above; do not hide the scope change behind a compatibility alias.
