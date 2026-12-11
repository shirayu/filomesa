# Acceptance Contract

CCW's supported scope is a claim that must be proven independently of the
production checker. The acceptance contract owns that proof: which scenarios
must exist, what each pipeline stage must produce, which executable source
shape represents each scenario, and how those expectations change without
letting a downstream stage redefine its own input.

The production checker does not read the acceptance inventory or its oracles.
They are test contracts for evaluating actual behavior, not configuration that
teaches the implementation which answer to return. The generated
[Scope Reference](scope-reference.md) owns the exhaustive current scenario
listing; this page owns the stable proof model behind it.

## Evidence model

| Concept | Stable responsibility |
| --- | --- |
| Scenario | Defines one input case whose meaning must remain distinguishable from the others |
| Expectation | Defines the scenario's classification, candidate contract, and required stage results |
| Fixture | Makes the scenario executable as TypeScript source, a selected expression, and a type graph |
| Required-scenario oracle | Freezes the required scenario set and non-trivial acceptance mappings independently of the actual inventory |
| Per-row fixture oracle | Binds a scenario to its selected expression, destination chain, payload presence or absence, and identity expectations |
| Harness | Builds the TypeScript `Program` and `TypeChecker` used to obtain actual stage output from the fixture |

An inventory row binds a scenario to its expectation. A row ID names that
contract, but the name is not acceptance evidence by itself. Executing every
ID against one representative fixture proves only that the loop ran; it does
not prove that ambiguous overloads, arity mismatches, spread arguments,
imported aliases, and owner graphs kept their distinct syntax and type-system
behavior.

## Source-of-truth layers

CCW deliberately separates four related contracts:

| Contract | Owner | Responsibility |
| --- | --- | --- |
| Runtime closed vocabulary | Python CCW contract model | Generates scope classifications, rejection reasons, metadata-unavailable reasons, and the exemption tag for TypeScript consumers |
| Actual acceptance inventory | TypeScript inventory | Records the scenarios, expectations, candidate contracts, and derived stage expectations implemented today |
| Independent required-scenario oracle | A separate Python model and vocabulary | Records the required scenario set and selected non-trivial acceptance mappings without deriving them from the actual inventory |
| Executable per-row fixture oracle | TypeScript test support | Owns source text, expression selection, payload presence and absence, and AST/`Program` identity expectations |

The TypeScript required-scenario artifact generated from the Python oracle is
a bridge for comparing the independent expectation with the actual inventory.
It is not an editable source of truth. The Python oracle does not share the
actual inventory's TypeScript builders or schema module.

This separation also has a practical boundary. Cross-runtime closed
vocabulary stays Python-owned instead of being copied into TypeScript, while
executable AST nodes, `TypeChecker` behavior, and reference identity stay in
TypeScript test support instead of being serialized into a generated data
artifact.

## Complete scenario evidence

Every accepted scenario has its own executable fixture oracle. Fixtures may
share small builders when their source shape is genuinely the same, but the
per-row oracle must retain every distinction that gives the scenario its
meaning. A missing oracle fails acceptance; it never falls back to a fixture
chosen only from a broad syntax category.

Complete consumption requires more than checking fields that happen to be
present:

- Expected absence is explicit. An unsupported or unavailable scenario must
  fail if an exact declaration payload leaks into it.
- Required-field assertion coverage is checked separately from scenario-ID
  coverage.
- Identity-bearing output is compared with the authoritative upstream object,
  not with another declaration that has the same text, kind, or source label.
- Mutation sensitivity is separate evidence: removing a required field or
  replacing an upstream AST reference with an equivalent-looking object must
  make the owning acceptance check fail.

The extractor, classifier, metadata, candidate, facts, and decision tests each
consume their stage's expectation set against row-specific actual output. The
boundary registry has a different acceptance boundary: selector capability is
tested against exact metadata and the candidate contract. It is not modeled as
a seventh `stageExpectations` field that does not exist.

## Independent oracle versus invariant

Stage expectations are derived from a scenario and its expectation so that a
single mapping owns their routine relationship. Recomputing that derivation
and comparing it with the stored result is useful: it prevents hand-edited
drift. It is still only an invariant check, because the same mapping could be
wrong on both sides.

Non-trivial branches of the derivation therefore need an independently owned
expectation in the required-scenario oracle or a focused test. The same rule
applies to branch or loop logic, TypeScript symbol resolution, external input,
filesystem or process state, and policy lookup. See
[Development](../development.md) for the repository-wide self-validation
policy; this page defines how CCW applies it.

## Frozen handoffs and contract changes

Each downstream stage consumes the published output of its upstream owners as
a frozen input contract. It must not repair missing evidence by searching the
AST again, resolving the type through a second path, or constructing a
synthetic payload. That would create another source of truth for the handoff
and allow the production path to pass while the owning stage remained wrong.

When a scenario classification, required field, payload source, or identity
handoff must change, return the change to the contract that owns it. Start with
the independent oracle and actual inventory when the accepted scope changes,
then update the affected fixture, stage expectation, implementation, and
generated reference in the same change.

| Discovered problem | Owning contract |
| --- | --- |
| Missing scenario or changed classification/scope tier | Required-scenario oracle and acceptance inventory |
| Missing destination, slot, or owner/leaf evidence | Extractor |
| Changed trusted/rejected provenance | Classifier |
| Changed exact/unavailable result | Metadata resolver |
| Changed required candidate field, payload source, or reference handoff | Candidate integration |
| Changed source, target, or already-contained fact | Facts |
| Changed selector capability or match semantics | Boundary registry |
| Changed decision order, exemption consumption, or public diagnostic | Decision integration |

Returning a change upstream is the normal route for preserving one owner, not
an implementation failure. Repeated returns of the same kind indicate that the
upstream contract or its freeze boundary is too weak and should be reconsidered
before downstream work continues.

Promoting a scenario into supported scope is compatibility-relevant because it
can expose new `CCW000` findings in existing frontend code. Changes to trusted
origins, generated source identities, or the production scan boundary carry
the same risk. Update the source of truth first, regenerate derived artifacts,
and resolve the newly exposed findings rather than hiding the scope change
behind an alias or downstream fallback.
