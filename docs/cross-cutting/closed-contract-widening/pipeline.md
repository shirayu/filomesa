# Detection Pipeline

CCW decides whether a single expression becomes a `CCW000` finding by passing
it through a fixed chain of stages. Each stage owns one responsibility and
explicitly does not compensate for gaps left by the stage before it -- if a
later stage finds it's missing information it needs, the fix is to correct
the earlier stage's contract, not to reach back into the syntax tree from
downstream.

## The stage chain

An expression moves through seven stages in a fixed order, each handing a
progressively richer object to the next. The question column is the one
question that stage is answering; everything else about the expression is
none of its business. [Extraction Rules](extraction-rules.md) explains the
stable Extractor and Metadata resolver evidence boundaries, while
[Classification Rules](classification-rules.md) explains the separate target
provenance decisions behind the stages 1-3 handoff.

| # | Stage | Question it answers | Hands to the next stage |
| ---: | --- | --- | --- |
| 1 | Extractor | Where does this value flow (call argument, object property, JSX prop, variable initializer, return, ...)? | `DestinationEvidence` |
| 2 | Classifier | Is the flow target's type a trustworthy provenance? | `TargetOrigin` |
| 3 | Metadata resolver | Can the target declaration be pinned down exactly? | `BoundaryMetadataResult` |
| 4 | Candidate integration | Do stages 1-3 combine into one complete candidate? | `ExpressionWideningCandidate` |
| 5 | Facts | Is the source a closed-contract value, and is the target a primitive? | facts |
| 6 | Boundary registry match | Is this an already-reviewed boundary? | match result |
| 7 | Decision | Which logical outcome wins, with exemption last? | decision result |

| Stage | Owns | Does not own |
| --- | --- | --- |
| Extractor | Producing syntactic evidence of where an expression's value flows | Trust judgments, boundary metadata, candidate assembly |
| Classifier | Judging whether the flow target's type is a trusted provenance (`direct` / `non_generic_alias`) or a rejection, with a reason | Boundary metadata construction, registry matching |
| Metadata resolver | Building exact or unavailable boundary metadata from trusted evidence | Matching against the registry, deciding rejection |
| Candidate integration | Combining extractor + classifier + metadata output into one complete candidate | Fact extraction, boundary matching, the `CCW000` decision |
| Facts | Extracting whether the source is a closed-contract value and whether the target is a primitive | Filling in gaps the candidate is missing |
| Boundary registry match | Matching exact metadata against the already-resolved reviewed-boundary registry | Re-deriving evidence, loading configuration |
| Decision | Applying outcome precedence to facts, the boundary match, and exemption validity | Loading configuration, emitting diagnostics, exemption-use bookkeeping, or re-deriving anything upstream |

Keeping syntax interpretation, trust judgment, and boundary construction in
narrow, independently testable stages makes the guaranteed scope verifiable
rather than merely asserted.

The usage-scan integration emits `CCW000`, records only exemptions that the
decision consumed, and then emits `CCW001` for recognized directives that were
invalid, unused, or misplaced.

## Handoff contract

The stage order is also an information boundary. A stage may consume the
published outputs that its contract names, but it may not obtain an
equivalent-looking answer through a second path:

- Candidate integration combines the extractor, classifier, and metadata
  outputs. It does not re-derive any of them.
- A declaration the extractor did not place in an exact slot cannot be
  rediscovered and promoted to exact by a later stage.
- A classifier rejection cannot be revived by candidate integration, facts,
  registry matching, or decision logic.
- Exact, unavailable, and no-slot evidence never gets promoted downstream.
- The metadata resolver does not match the registry; the registry matcher does
  not repair missing exact metadata by traversing the AST.
- Facts consume a complete candidate and do not fill candidate gaps.
- Decision consumes facts and the boundary match. It does not re-derive
  evidence, provenance, metadata, facts, or selector identity.

Identity-bearing payload follows the same rule. The actual upstream AST and
`Program` references are the contract values; another object with the same
text, syntax kind, or source label is not an interchangeable handoff.

Candidate integration legitimately consumes several upstream outputs, so this
contract is not a simplistic rule that every stage may see only its immediate
predecessor. It is a rule that every input has one published owner and cannot
be reconstructed elsewhere. [Acceptance Contract](acceptance.md) explains how
the owning tests prove coverage, absence, identity preservation, and mutation
sensitivity separately. Its
[contract routing table](acceptance.md#frozen-handoffs-and-contract-changes)
also identifies the owner to which an incomplete handoff returns.

[Scope and Decisions](scope-and-decisions.md) defines the accepted scope tiers,
the meaning of a clean run, and the fixed precedence applied by the final
decision stage.
