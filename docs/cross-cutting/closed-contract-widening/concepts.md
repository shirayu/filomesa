# Core Concepts

These are the concepts most likely to be misread on first contact with CCW.
All of them are stable design commitments -- code implementing the checker
will change, but these distinctions should not.

## Trust and payload are not the same thing

A resolved `ts.Type` (or a contextual type, or a resolved call signature) may
be carried through the pipeline as data -- a later stage can use it to build a
diagnostic message or match it against the registry. That is a **payload**.
It is never, by itself, a **trust** justification.

```ts
checker.getContextualType(expr); // TypeScript can answer: "string"

// This is not proof that CCW may responsibly report a widening here.
// The contextual type could be "string" because of how a generic or
// conditional type graph happened to resolve, not because the target is
// genuinely a direct primitive declaration.
```

Trust -- "this expression may be reported as `CCW000`" -- is derived from
syntactic provenance (is the target declaration itself a primitive, or a
chain of non-generic aliases that bottom out in one), never from the fact
that TypeScript's type resolution happened to produce a primitive-shaped
answer. Treating "TypeScript resolved it" as sufficient trust is exactly the
shape of design this checker deliberately avoids (see
[Why CCW Exists](why.md)).

## Object-property owner and leaf: two separate provenance checks

For a property in an object literal passed directly as a call argument, CCW
checks the provenance of the parameter object (**owner**) separately from the
provenance of the property slot (**leaf**). This separate proof belongs only
to object-property candidates.

```ts
declare const selected: string;
declare function accept<T>(options: { role: T }): void;

accept({ role: selected }); // generic owner/leaf graph: future rejection
```

The contextual expression type may resolve to `string`, but the parameter
owner and its `role: T` leaf still contain the function's type parameter. The
Classifier therefore returns `future_generic_owner_object_graph`; a resolved
leaf payload does not establish object-property trust by itself.

| Example | Owner | Leaf | Outcome |
| --- | --- | --- | --- |
| `f({ role: e })`, `f`'s parameter is a concrete object type | direct | direct | supported |
| `f<T>({ role: e })`, `f`'s parameter contains `role: T` | generic | generic | future rejection |

An object literal stored in a variable is a different structural case: its
property has no direct-call slot and is rejected as `interprocedural_flow`
before owner/leaf provenance is considered. JSX props and callback returns
also use separate contracts rather than this object-property proof. JSX keeps
the component declaration for boundary-capability identity; callback returns
classify their return target provenance. See
[Extraction Rules](extraction-rules.md#object-property-slots-and-jsx-identity)
for the object-slot and JSX identity boundaries.

## Slot: keeping "a declaration exists" distinct from "the declaration is exact"

At a call, object, or JSX boundary, declaration or type-node payload may still
exist even when the Extractor cannot prove an exact slot. An unavailable rest
slot, for example, can retain that payload for later type analysis. The slot
does not itself prove that the Classifier will trust the target or that a
candidate will be built. If exactness or trust were inferred from payload
presence, a later stage could misread "a declaration is available for type
analysis" as "this is an exact, trusted, registry-addressable target."

CCW's evidence types close off that misreading by construction: each
destination kind carries a closed, three-way union (a **slot**), so exactness
comes from the selected union member rather than optional-field presence.

```mermaid
flowchart TB
    subgraph slot["The three slot states"]
      EX["exact slot<br/>may back exact boundary metadata;<br/>carries a declaration"]
      UN["unavailable slot<br/>not exact;<br/>may carry type-analysis payload"]
      NO["no slot<br/>not a boundary at all;<br/>reason: arity_mismatch, dynamic_key, ..."]
    end
    EX -->|"if the classifier trusts the target,<br/>metadata can be exact"| M["eligible for registry match"]
    UN -->|"if the classifier trusts the target,<br/>metadata remains unavailable"| U["candidate cannot be<br/>matched by exact boundary"]
    NO -->|"consumed as rejection grounds"| R["never becomes a candidate"]
```

The frozen spread-to-rest acceptance scenario is one case where the
Classifier trusts an unavailable rest slot. It does not make every expression
flowing to a rest declaration trustworthy; see
[Scope and Decisions](scope-and-decisions.md#scope-tiers-every-case-falls-into-exactly-one-of-five-buckets)
and the generated [Scope Reference](scope-reference.md).

The slot discriminant, not the presence of an optional declaration, is the
proof of exactness. An unavailable slot carries a reason and may retain
declaration or type-node payload needed for provenance analysis -- an
unavailable rest slot is one example -- but, when the Classifier trusts that
target, the metadata resolver can only turn it into unavailable metadata,
never exact boundary metadata. A no-slot state carries only the reason that
the target slot itself could not be represented. The registry matcher
therefore never treats either state as an exact capability.

## Fail-closed over fail-open

CCW consistently prefers to fail loudly on an unhandled case rather than
silently fold it into an existing one.

| Posture | What it looks like | Consequence |
| --- | --- | --- |
| Fail-open | An unlisted syntax shape silently falls back to an existing case; a parameter slot that can't be found falls back to "the last parameter" | An unconsidered case quietly pretends to be a different, already-handled case, and passes review looking fine |
| Fail-closed | An exhaustive `switch` with a `never` check on the default branch; an unregistered scenario fails its test rather than being skipped | An unconsidered case is surfaced immediately, as a compile error or test failure, the moment it's introduced |

In practice: a `default` branch on a union `switch` inside the checker is a
signal to stop and ask whether a case is being silently absorbed, not a
convenience to reach for.

## Runtime concepts need independent acceptance evidence

The distinctions on this page are production proof concepts. Claiming that
every supported scenario preserves them requires a separate acceptance model:
scenario-specific fixtures, independently owned expectations, explicit
absence checks, and identity-preserving stage handoffs. See
[Acceptance Contract](acceptance.md) for that proof model and for the route a
contract change follows when an upstream handoff is incomplete.
