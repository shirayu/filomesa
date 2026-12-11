# Extraction Rules

[Detection Pipeline](pipeline.md) names the seven stages and what each may
consume. [Scope Reference](scope-reference.md) lists every case the acceptance
inventory commits to. This page states the stable Extractor slot and identity
rules that feed the stage 1-3 handoff; [Classification Rules](classification-rules.md)
owns the separate target-provenance judgment.

This page does not restate branch order, exhaustive case tables, or function
signatures. The acceptance fixtures and generated scope reference own that
level of detail. Each section states the evidence boundary, the
misclassification it prevents, and the check that owns the accepted behavior.

## Call boundary slots

### Ambiguous overload candidates are independently re-checked

When a call has multiple overload candidates, the Extractor does not trust
`checker.getResolvedSignature()`'s pick by itself. It independently re-checks
every candidate's parameter assignability at the argument's position and
treats the call as resolved only when exactly one candidate matches. Any other
match count becomes an ambiguous-overload slot, which the Metadata resolver
preserves as metadata unavailable rather than exact.

Trusting the resolved signature directly can silently accept an
arity-mismatched call as a valid exact parameter slot: its parameter list alone
does not prove that the actual argument at this position corresponds to it.

Owning check: the call-parameter-slot fixtures covering resolved and ambiguous
overloads, plus the non-rest arity-mismatch contrast.

### Rest slots and rest fallback are Extractor-local evidence

The Extractor marks a parameter declaration with
`ParameterDeclaration.dotDotDotToken` as an unavailable rest slot rather than
an exact slot. When an argument index has no directly corresponding parameter,
the Extractor falls back to the call's last parameter only when that
declaration has the same structural rest marker. An argument index beyond a
non-rest parameter list is an arity mismatch instead. Parameter names never
participate in either decision.

This slot result is stage-local evidence; it does not establish trusted
provenance by itself. The acceptance inventory currently freezes the
spread-to-rest case as the end-to-end metadata-unavailable candidate:

```ts
declare const values: string[];
declare const extra: string;
declare function f(...rest: string[]): void;
f(...values); // spread-to-rest candidate: trusted, but boundary metadata is unavailable

declare function g(value: string): void;
g("first", extra); // no parameter slot: g has no trailing rest declaration
```

The spread-to-rest fixture does not independently prove the argument-index
fallback branch: its spread expression corresponds directly to the declared
rest parameter. The accepted checks therefore own the spread-to-rest slot and
candidate behavior, plus the separate non-rest arity mismatch, but do not claim
end-to-end coverage of rest fallback.

## Object-property slots and JSX identity

### Object property slot classification is structural, not data-flow based

Object property slots have three distinct structural outcomes. A property in a
top-level object literal passed directly as a call argument can be exact. A
property whose containing object literal is itself inside another property
assignment is unavailable with `nested_path`. A non-nested property whose
object literal is not a direct call argument has no slot, with
`interprocedural_flow`.

```ts
accept({ role: selected }); // exact property slot
accept({ filters: { role: selected } }); // unavailable: nested_path
const options: { role: string } = { role: selected }; // no slot: interprocedural_flow
```

These outcomes come entirely from AST shape; no data-flow analysis
participates. This is one instance of CCW's general refusal to build a
data-flow inference engine (see [Core Concepts](concepts.md)), not a design
conclusion reached independently for this boundary.

Owning check: the extractor fixtures for direct object properties, nested
object paths, and interprocedural object flow.

### JSX component declaration identity unwraps aliases

A JSX tag name's component declaration is resolved by unwrapping any
`SymbolFlags.Alias` on the tag's symbol, through the same declaration
resolution helper the Classifier uses for ordinary type references. An
imported component (`import { Widget } from "./widget"`) resolves to `Widget`'s
actual declaration, not the import specifier, so its boundary-registry selector
can match by the real declaration's file.

This was adopted to remove an asymmetry: other type-reference resolution in
CCW already unwrapped aliases, and the JSX tag path did not. It is the newly
adopted contract, not a previously intended behavior that was merely
unimplemented.

```ts
import { Widget } from "./widget";
<Widget role={workflowId} />; // resolves to Widget's real declaration
```

Owning check: the Extractor's JSX declaration-identity fixtures, covering both
a same-file component and an imported alias.

## Fail-closed evidence and future extension

The Extractor preserves exact, unavailable, and no-slot states rather than
promoting one downstream. The Metadata resolver may build exact metadata only
from exact trusted evidence; it preserves an unavailable reason and never
turns no-slot evidence into a boundary capability. The Classifier and later
stages do not reconstruct missing declarations or replace either state.

Changing one of these rules can change accepted scope or the exact capability
used by the reviewed-boundary registry. Follow
[Acceptance Contract](acceptance.md#frozen-handoffs-and-contract-changes):
update the independent oracle and inventory first when scope changes, then the
fixture, stage expectation, implementation, and generated
[Scope Reference](scope-reference.md) in the same change. Update this page
last.
