# Classification Rules

[Detection Pipeline](pipeline.md) names the seven stages and what each may
consume. [Scope Reference](scope-reference.md) lists every case the
acceptance inventory commits to. Neither answers the question a
re-implementer or reviewer has when two similar inputs classify differently:
*where exactly is the line drawn, and why there and not one step over?*

This page is the middle layer between those two: it states the stable
Classifier rules for trusted or rejected target provenance.
[Extraction Rules](extraction-rules.md) owns the separate destination-slot and
declaration-identity decisions. This page does not restate branch order,
exhaustive case tables, or function signatures -- the acceptance fixtures and
generated scope reference own that level of detail. Each section states the
rule, the misclassification it prevents, and, where useful, a minimal
contrasting example. The acceptance contract remains the authority for which
cases are independently frozen.

## Trusted provenance boundaries

### A literal union is trusted or rejected as one unit

A string-literal union is trusted only when every member is either the
`string` keyword or a string-literal type. A single non-string member (e.g. a
numeric literal) rejects the whole union, not just the differing member. This
follows from what CCW's trust judgment protects: a closed vocabulary's shape
as a whole, not individual members. Partially trusting a mixed union would
make "which part of this union is unsafe" ambiguous at the exact point the
diagnostic needs to be precise.

```ts
type Role = "admin" | "member"; // trusted: every member is a string literal
type Mixed = "admin" | 1; // rejected as a whole: one non-string member taints the union
```

The supported `literal-union-call-argument` acceptance row freezes the
all-string case. Mixed unions remain fail-closed rather than being partially
trusted.

### An inline type literal is trusted only behind a non-generic alias

An inline object type literal (`{ a: string }`) is trusted only when reached
through a non-generic alias origin; the same shape written as a direct target
is not trusted. This is a deliberately narrow, frozen exception, not a general
rule about object-like shapes: `interface` and `class` are excluded from both
the `direct` and `non_generic_alias` origins entirely, and the type literal
carve-out exists only on the alias side.

```ts
type Payload = { role: string }; // non_generic_alias origin: type literal shape is trusted
function f(payload: { role: string }) {} // direct origin: same shape, not trusted
```

### Alias re-visitation ends proof; it is not classified as circular

The classifier tracks already-visited alias declarations while walking an
alias chain. Reaching an already-visited alias ends the proof attempt with no
special "circular" reason. If classification subsequently reaches the same
declaration through the non-generic alias fallback, the result is
`future_wrapped_generic_alias_graph`, not `unresolved`. This safeguard exists
to stop unbounded alias-chain walks, not to detect or name circularity as a
distinct concept. A generic alias is independently rejected on its generic
shape without relying on alias re-visitation.

## Type graphs CCW does not currently trust

### Containers are outside trust proof, but specificity still selects the rejection

An array, tuple, `Array<T>`, `ReadonlyArray<T>`, or `readonly T[]` target does
not become trusted merely because its element type is concrete. Element
specificity can still select the rejection reason: the frozen concrete
`string[]` case is a `future_direct_concrete_container_target`, while the
frozen generic `T[]` and `ReadonlyArray<T>` cases are unsupported
generic-container rejections. The generated scope reference owns the
exhaustive distinction; the stable rule here is that container element types
never establish trusted provenance. Owning check: the classifier acceptance
rows for concrete and generic container targets.

### Builtin utility types are identified by declaration provenance, not name text

A type reference name such as `Omit`, `Pick`, `Partial`, or `Record` is
checked against a name-text candidate list only as a pre-filter. The
classifier resolves the actual declaration and confirms it originates from a
default-library source file (`Program.isSourceFileDefaultLibrary()`) before
treating it as a builtin utility type; a user-defined local type sharing one
of those names but not declared in a default-library file does not match
(`type Omit<T, K> = T` locally does not count as the builtin). Name text
alone cannot distinguish a standard-library utility type from a same-named
local type, so declaration provenance is the adopted source of truth,
aligning this check with the same approach the rest of the classifier
already uses elsewhere. This is the newly adopted contract, not a
long-standing design.

Owning check: the Classifier's builtin-utility-type fixtures, covering both a
genuine builtin reference and a same-named local shadow.

## Fail-closed and future extension

Every rule above ends in a resolved trusted origin or a closed rejection
reason. The Classifier never substitutes unavailable or no-slot evidence for
either result; those states remain owned by the Extractor and Metadata resolver
as described in [Extraction Rules](extraction-rules.md). A target shape this
page does not name is not silently folded into an adjacent rule -- it is either
already covered by the acceptance inventory or genuinely unhandled, where the
fail-closed posture in [Core Concepts](concepts.md) applies.

Changing any rule here is a scope change in the sense
[Ownership](ownership.md#when-scope-gets-reconsidered) describes: it can add
or remove `CCW000` findings in existing frontend code. Follow
[Acceptance Contract](acceptance.md#frozen-handoffs-and-contract-changes) --
update the independent oracle and inventory first, then the fixture, stage
expectation, implementation, and generated [Scope Reference](scope-reference.md)
in the same change, and update this page last.
