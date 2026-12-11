# Scope and Decisions

[Detection Pipeline](pipeline.md) defines how evidence moves through the seven
stages without being reconstructed downstream. This page defines which
scenario classes CCW accepts, what the absence of `CCW000` means, and how the
final decision orders otherwise-valid outcomes.

## What CCW guarantees

CCW reports `CCW000` only when it can resolve, for the specific expression, a
closed-contract source value and a plain-primitive target with `direct` or
`non_generic_alias` provenance, rather than a rejected type graph.
Supported destinations include assignments, variable initializers, returns,
call arguments, object properties, and JSX props. The generated
[Scope Reference](scope-reference.md) is the exhaustive acceptance inventory;
this prose intentionally does not duplicate every supported syntax row.

Exact target-side declaration metadata is a narrower contract used by the
reviewed-boundary registry. Function parameters, top-level object properties,
and plain JSX props can carry exact metadata and can therefore match a
registered boundary. Other supported destinations can still produce
`CCW000`; they simply have no registry-addressable boundary. When metadata is
explicitly unavailable, the candidate remains trustworthy but CCW stays
silent: it cannot determine whether a reviewed boundary should suppress the
finding. This silence does not consume an exemption. A recognized exemption
that suppresses no finding is reported as unused (`CCW001`); unrecognized
tag-like text is ignored and cannot suppress `CCW000`.

For example, given a generated brand `WorkflowId` and a function that declares
a plain-primitive parameter:

```ts
function logWorkflow(id: string) {}

declare const workflowId: WorkflowId;

logWorkflow(workflowId); // CCW000: call parameter target is exact -> reported
```

`logWorkflow`'s single, non-overloaded parameter is an exact `direct` target,
so CCW reports `CCW000` and this destination could also be matched by the
reviewed-boundary registry. Contrast that with a nested object boundary path,
which the same rules classify as trustworthy but not exact, and stays silent
even though the same kind of widening happens:

```ts
function logPayload(payload: { meta: { id: string } }) {}

logPayload({ meta: { id: workflowId } }); // no CCW000: metadata unavailable for a nested path, not proven safe
```

The next section names the exact bucket each unreported case falls into. That
distinction separates "not evaluated yet" from "evaluated and found not exact
enough" from "will never be evaluated."

## Scope tiers: every case falls into exactly one of five buckets

CCW's design commits to a closed classification: any scenario the checker
could ever encounter is one of the following. Treating an unclassified case as
"the checker will figure it out" is exactly the failure mode the pipeline is
built to avoid.

| Tier | Meaning | Example | Pipeline outcome |
| --- | --- | --- | --- |
| Supported | The checker is fully responsible for this case | A call argument flowing to a plain `string` parameter | Becomes a complete candidate; reported as `CCW000` unless the boundary is registered or exempted |
| Metadata unavailable | The candidate is trustworthy, but its boundary can't be represented exactly | An ambiguous overload, a spread-to-rest argument, a nested object property path | Becomes a candidate but cannot be matched against the registry; no finding is emitted |
| Future rejection | Evaluated today, not evaluated as scope: the checker could plausibly extend to this shape later, but does not attempt it now | A generic/conditional/mapped type-alias graph, a direct concrete array/tuple target, a callback return whose type is inference-derived | Rejected by the classifier with a `future_*` reason |
| Unsupported rejection | Out of scope as a matter of policy, not a temporary limitation | A dynamic computed key, a namespace/member JSX target (`<UI.Input />`), a generic array/object-property/callback-return owner, an arity mismatch | Rejected by the classifier with a reason such as `dynamic_key` |
| Out of scope | Not the resolver's responsibility at all | Exemption-tag parsing, boundary-registry loading | Handled and verified by a different owning stage entirely |

The line between "future rejection" and "unsupported rejection" is not
"generic vs. not generic" -- both tiers include generic-shaped cases. It is
whether the checker's design considers the shape a plausible future extension
of the trusted-candidate set (a concrete array/tuple target, an
inference-derived callback, a still-generic-but-otherwise-regular alias graph)
or a shape the design treats as out of scope regardless of future extension
(a dynamic key, a namespace-qualified JSX tag, a generic type actually used as
a type parameter or owner object). See [Ownership](ownership.md) for how
something moves from one tier to the other.

The examples above are illustrative, not exhaustive. See
[Scope Reference](scope-reference.md) for the generated, complete listing of
every case the checker's acceptance inventory currently commits to, grouped by
tier. Because the reference is generated directly from that inventory, it
cannot drift from the inventory. Generation alone does not prove production
behavior: the executable per-row fixtures and stage acceptance tests compare
the inventory's independently owned expectations with actual checker output.
See [Acceptance Contract](acceptance.md) for that proof boundary.

## Interpreting no `CCW000`

The absence of a finding can mean the target is genuinely a reviewed or
exempted boundary, or it can mean the case falls outside supported scope and
was never evaluated. Do not read a clean CCW run as confirmation that closed
contracts are preserved end-to-end at unsupported boundaries; treat those as
unproven until a future task moves them into supported scope (see
[Ownership](ownership.md)).

It can also mean the CCW decision-context preflight was unavailable. This
preflight validates the policy, builds the generated-contract source-identity
registry, and resolves every reviewed-boundary selector atomically before the
usage scan starts CCW analysis. A missing or unreadable policy, invalid shape,
stale selector, or ambiguous selector prevents a partial or untrusted context
from reaching the expression pipeline; preflight is not an eighth stage.

Configuration failure is reported by the separate
`lint:contracts:closed-contract-widening` owner gate; the frontend usage scan
does not turn config failures into per-source diagnostics. Consequently, a
standalone usage scan with no `CCW000` findings is not evidence that the config
was valid. The aggregate contract gates run both responsibilities (see
[Owning quality gates](README.md#owning-quality-gates)).

## The decision stage's fixed order

The final stage applies outcomes in a fixed precedence. Facts, boundary
matching, and exemption lookup may already have been computed; the table
defines which result wins, not their physical evaluation order. Changing this
order changes which boundaries get to consume an exemption.

| Step | Check | If it stops the sequence here |
| ---: | --- | --- |
| 1 | Is the source a closed contract or semantic brand? | No -> no finding |
| 2 | Is the target a primitive-widening destination? | No -> no finding |
| 3 | Does the target already carry the source contract? | Yes -> no finding |
| 4 | Is this exact boundary registered as reviewed? | Yes -> no finding |
| 5 | Is exact boundary metadata unavailable? | Yes -> no `CCW000`; the candidate remains unreported and an exemption is not consumed |
| 6 | Is a `closed-contract-boundary-exempt` tag present? | Yes -> suppressed (exemption consumed here) |
| -- | (fell through all checks) | `CCW000` |

An exact registered boundary is checked before metadata unavailability, so a
registered boundary remains a deliberate no-finding outcome. The integration
marks an exemption as consumed only when it suppresses an otherwise-emitted
`CCW000`. An exemption that suppressed nothing because an earlier outcome won
or because metadata was unavailable remains unused. After all decisions,
every unconsumed or invalid recognized directive becomes
`CCW001`; unrecognized tag-like text is neither consumed nor reported as
`CCW001` and cannot suppress `CCW000`.
