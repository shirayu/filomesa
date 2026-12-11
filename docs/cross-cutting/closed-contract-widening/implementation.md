<!-- implementation-symbols
Purpose: List every concrete implementation symbol referenced by this page so
repository checks can detect drift between the documentation and the code.
Keep this manifest in sync when referenced symbols are added, renamed, moved,
or removed. This block is machine-readable and does not define a public API.

scripts/lint/ts/contracts/closed-contract-widening/contracts.gen.ts:
  - BoundaryMetadataUnavailableReason
  - CLOSED_CONTRACT_BOUNDARY_EXEMPTION
  - ResolverMatrixClassification
  - TargetRejectionReason
scripts/lint/ts/contracts/closed-contract-widening/derive-stage-expectations.ts:
  - deriveStageExpectations
scripts/lint/ts/contracts/closed-contract-widening/inventory-required.ts:
  - REQUIRED_AUDIT_SCENARIO_ROWS
scripts/lint/ts/contracts/closed-contract-widening/inventory-rows.ts:
  - RESOLVER_INVENTORY_ROWS
scripts/lint/ts/contracts/closed-contract-widening/inventory-schema.ts:
  - ResolverInventoryExpectation
  - ResolverInventoryRow
  - ResolverInventoryScenario
  - ResolverStageExpectations
scripts/lint/ts/contracts/closed-contract-widening/required-scenarios.gen.ts:
  - REQUIRED_AUDIT_SCENARIOS
  - RequiredAuditScenario
scripts/lint/ts/contracts/semantic-types-frontend/candidates.ts:
  - shouldScan
scripts/lint/ts/contracts/semantic-types-frontend/check-semantic-types-frontend.ts:
  - checkFrontendUsage
scripts/lint/ts/contracts/semantic-types-frontend/widening-boundary-config.ts:
  - ClosedContractWideningConfig
  - RuntimeBoundarySelector
  - validateClosedContractWideningConfig
scripts/lint/ts/contracts/semantic-types-frontend/widening-boundary-identity.ts:
  - boundarySelectorIdentityKey
scripts/lint/ts/contracts/semantic-types-frontend/widening-boundary-registry.ts:
  - BoundaryRegistryResolution
  - resolveBoundaryRegistry
scripts/lint/ts/contracts/semantic-types-frontend/widening-boundary.ts:
  - BoundaryRegistry
  - BoundaryRegistryMatch
  - ResolvedBoundarySelector
  - boundaryRegistryMatchForCandidate
  - matchExactBoundaryMetadata
scripts/lint/ts/contracts/semantic-types-frontend/widening-candidate.ts:
  - candidateForTrustedEvidence
  - expressionWideningAnalysisForExpression
scripts/lint/ts/contracts/semantic-types-frontend/widening-checker.ts:
  - CcwDecisionContext
  - ccwContextForProgram
  - checkCcwUsage
scripts/lint/ts/contracts/semantic-types-frontend/widening-classifier.ts:
  - classifyTargetOrigin
scripts/lint/ts/contracts/semantic-types-frontend/widening-decision.ts:
  - WideningDecisionResult
  - wideningDecisionForCandidate
scripts/lint/ts/contracts/semantic-types-frontend/widening-extractor-oracle-builders.test-support.ts:
  - ExtractorRowOracle
scripts/lint/ts/contracts/semantic-types-frontend/widening-extractor-oracles.test-support.ts:
  - rowOracles
scripts/lint/ts/contracts/semantic-types-frontend/widening-extractor.ts:
  - destinationEvidenceForExpression
scripts/lint/ts/contracts/semantic-types-frontend/widening-facts.ts:
  - ContractSourceRegistry
  - WideningFactsResult
  - contractSourceRegistryForProgram
  - wideningFactsForCandidate
scripts/lint/ts/contracts/semantic-types-frontend/widening-harness.ts:
  - expressionByText
  - wideningFixtureProgramFromFiles
scripts/lint/ts/contracts/semantic-types-frontend/widening-metadata.ts:
  - boundaryMetadataForTrustedEvidence
scripts/lint/ts/contracts/semantic-types-frontend/widening.ts:
  - BoundaryMetadataResult
  - CallParameterSlotEvidence
  - DestinationEvidence
  - ExpressionWideningCandidate
  - FunctionParameterEvidence
  - JsxPropSlotEvidence
  - ObjectPropertySlotEvidence
  - TargetOrigin
  - TrustedCandidateEvidence
  - scanExpressionWideningCandidates
scripts/packages/closed_contract_widening/contracts.py:
  - BoundaryMetadataUnavailableReason
  - CLOSED_CONTRACT_BOUNDARY_EXEMPTION
  - ResolverMatrixClassification
  - TargetRejectionReason
scripts/packages/closed_contract_widening/required_scenario_models.py:
  - RequiredAuditScenario
scripts/packages/closed_contract_widening/required_scenarios.py:
  - REQUIRED_AUDIT_SCENARIOS
-->

# Implementation Map

This page maps the stable CCW concepts to concrete, searchable TypeScript and
Python symbols. Use IDE symbol search or `rg` to locate them. The other pages in
this directory remain the owners of behavior and policy.

## The implementation is not class-based

CCW has no central checker class or stage objects. Its runtime design is:

- discriminated unions carry evidence and results between stages;
- one function owns each transformation;
- a small integration function constructs context, invokes the stages, and
  turns decisions into diagnostics.

Symbol names are the navigation anchors on this page. File placement is not
part of the contract and may change without changing the pipeline.

## Production entry and integration

The production call path is:

```text
checkFrontendUsage()
  -> build one TypeScript Program and TypeChecker
  -> ccwContextForProgram()
  -> for each shouldScan() source file
       -> checkCcwUsage()
```

| Symbol | Concrete responsibility |
| --- | --- |
| `checkFrontendUsage()` | Creates the shared TypeScript program and invokes all frontend semantic-type checks |
| `shouldScan()` | Decides whether a source file belongs to the production usage-scan boundary |
| `ccwContextForProgram()` | Validates CCW config, resolves the boundary registry atomically, and builds generated-source identities |
| `CcwDecisionContext` | Carries the diagnostic text, resolved boundary registry, source registry, and exemption-reason policy |
| `checkCcwUsage()` | Scans one source file, obtains facts and boundary matches, invokes the decision, tracks consumed directives, and emits `CCW000` / `CCW001` |

`ccwContextForProgram()` runs once for the program. `checkCcwUsage()` returns no
CCW diagnostics when that complete context is unavailable; config validation
is reported by the separate owner gate.

## Contract source ownership

`contractSourceRegistryForProgram()` accepts an optional explicit source-file
set. When supplied, every `SourceFile` must be the exact identity returned by
the supplied `Program` for its file name, and the set must not contain a
duplicate identity or normalized path. Registry discovery scans only that set.
The default argument remains `program.getSourceFiles()`, so the production
`ccwContextForProgram()` path continues to publish identities from the complete
production Program.

The widening fixture harness exposes each group's entry `SourceFile`, all
fixture `SourceFile` identities, and a normalized fixture-relative-path map.
Shared inventory Programs select contract and semantic-brand modules from that
map by row-owned paths before constructing a registry. This preserves symbol
identity inside one Program while preventing another group's generated module
from becoming a source identity for the current row. Row-level generated-source
oracles likewise receive the selected module identity; whole-repository
generated inventories remain separate scans.

## Runtime structures

These are the actual objects referred to by the concept and pipeline docs.

| Document concept | Concrete type | Shape to inspect |
| --- | --- | --- |
| Extracted destination | `DestinationEvidence` | Union of call, spread-to-rest, return, callback-return, variable, assignment, object-property, and JSX evidence |
| Slot | `CallParameterSlotEvidence`, `ObjectPropertySlotEvidence`, `JsxPropSlotEvidence` | Closed exact / unavailable / no-slot variants appropriate to each destination |
| Trusted or rejected provenance | `TargetOrigin` | `trusted` with `direct` / `non_generic_alias`, or `rejected` with a generated reason |
| Owner/leaf proof | `TrustedCandidateEvidence` | Separate `owner` and `leaf` evidence parts for object-property candidates |
| Boundary exactness | `BoundaryMetadataResult` | `exact` metadata or `unavailable` with a generated reason |
| Complete candidate | `ExpressionWideningCandidate` | Expression identity, target, trusted origin, and optional boundary/owner-leaf evidence |
| Source identities | `ContractSourceRegistry` | Generated closed-contract and semantic-brand symbol identities for one program |
| Source and target facts | `WideningFactsResult` | Proven source-contract plus primitive target, or an explicit `no_facts` reason |
| Registry result | `BoundaryRegistryMatch` | Registered boundary or a closed non-match reason |
| Final logical result | `WideningDecisionResult` | `CCW000` issue result or a closed no-issue reason |

The word *payload* in the docs means an AST or `ts.Type` reference carried by
one of these structures. The discriminant (`kind`) determines whether it is
trusted or exact; field presence alone never does.

The stage order and each stage's responsibility are defined in the
[Detection Pipeline](pipeline.md). This page keeps the production entry path,
runtime structure names, and a concrete finding trace as implementation
navigation. `scanExpressionWideningCandidates()` visits every expression and
retains only candidate results. Rejected and non-destination expressions
remain visible through `expressionWideningAnalysisForExpression()` for
acceptance tests and debug summaries, but do not enter production decision
integration.

## Concrete trace of one finding

For `logWorkflow(workflowId)`, where `workflowId` has generated type
`WorkflowId` and the parameter is declared as `string`, the concrete values are:

1. The extractor returns `FunctionParameterEvidence` with
   `source: "call_argument"` and an `exact_parameter_slot`.
2. The classifier returns `TargetOrigin` as
   `{ kind: "trusted", origin: "direct" }`.
3. The metadata resolver returns exact `call_parameter` metadata containing the
   authoritative parameter declaration.
4. Candidate integration produces one `ExpressionWideningCandidate` retaining
   the original expression, target type node, declaration, and metadata.
5. Facts resolve `WorkflowId` through `ContractSourceRegistry` and classify the
   parameter target as primitive.
6. Boundary matching returns `selector_not_registered` unless that exact
   parameter capability is in the resolved registry.
7. Decision returns `{ kind: "issue", code: "CCW000" }` unless a valid local
   exemption wins at the final step.
8. `checkCcwUsage()` attaches the expression's file/line/column and configured
   message to the emitted issue.

This trace changes at the first stage whose closed result differs. For example,
a generic alias stops at classifier rejection. In the separately frozen
spread-to-rest scenario, the Extractor produces an unavailable rest slot, the
Classifier trusts that destination, and the resulting candidate carries
unavailable boundary metadata into decision. This accepted scenario does not
make every ordinary argument flowing to a rest declaration trustworthy.

## Boundary configuration structures

| Concern | Concrete symbols |
| --- | --- |
| Parsed config | `ClosedContractWideningConfig`, `validateClosedContractWideningConfig()` |
| Configured selectors | `RuntimeBoundarySelector` and its function-parameter, object-property, and JSX variants |
| Canonical selector identity | `boundarySelectorIdentityKey()` |
| Atomic resolution | `resolveBoundaryRegistry()` -> `BoundaryRegistryResolution` |
| Resolved capability | `ResolvedBoundarySelector`, stored by `BoundaryRegistry` |
| Candidate matching | `matchExactBoundaryMetadata()`, `boundaryRegistryMatchForCandidate()` |

Selector resolution and candidate matching intentionally remain separate.
Resolution uses the complete program to publish one valid registry; matching
only compares that registry with exact candidate metadata.

## Acceptance structures

Acceptance symbols are separate from the production call path.

| Contract | Concrete symbols |
| --- | --- |
| Cross-runtime vocabulary | Python `ResolverMatrixClassification`, `TargetRejectionReason`, `BoundaryMetadataUnavailableReason`, and `CLOSED_CONTRACT_BOUNDARY_EXEMPTION`; generated TypeScript constants/types carry them across runtimes |
| Independent required scenarios | Python `RequiredAuditScenario` and `REQUIRED_AUDIT_SCENARIOS` |
| Generated required-scenario bridge | TypeScript `RequiredAuditScenario` and `REQUIRED_AUDIT_SCENARIOS`, re-exported as `REQUIRED_AUDIT_SCENARIO_ROWS` |
| Actual inventory | `ResolverInventoryScenario`, `ResolverInventoryExpectation`, `ResolverStageExpectations`, `ResolverInventoryRow`, and `RESOLVER_INVENTORY_ROWS` |
| Derived stage expectations | `deriveStageExpectations()` |
| Executable fixture oracle | `ExtractorRowOracle` and `rowOracles` |
| TypeScript execution harness | `wideningFixtureProgramFromFiles()`, `expressionByText()`, and the returned `Program` / `TypeChecker` identities |

The inventory says what result is accepted. The per-row fixture oracle supplies
the source and identity-bearing objects used to test it. Production code does
not import either one.

## Where to start a change

| Intended change | First symbols to inspect |
| --- | --- |
| Recognize another destination syntax | `DestinationEvidence`, `destinationEvidenceForExpression()` |
| Trust or reject another target graph | `TargetOrigin`, `classifyTargetOrigin()` |
| Change exact/unavailable boundary semantics | `BoundaryMetadataResult`, `boundaryMetadataForTrustedEvidence()` |
| Change required candidate payload | `ExpressionWideningCandidate`, `candidateForTrustedEvidence()` |
| Change generated source recognition | `ContractSourceRegistry`, `contractSourceRegistryForProgram()`, `wideningFactsForCandidate()` |
| Add or change a reviewed selector capability | `RuntimeBoundarySelector`, `ResolvedBoundarySelector`, `resolveBoundaryRegistry()`, `matchExactBoundaryMetadata()` |
| Change outcome precedence or diagnostic integration | `wideningDecisionForCandidate()`, then `checkCcwUsage()` |
| Change supported scope | Python `REQUIRED_AUDIT_SCENARIOS` and TypeScript `RESOLVER_INVENTORY_ROWS` first, then the owning runtime stage and `rowOracles` |

Follow the freeze and routing rules in
[Acceptance Contract](acceptance.md#frozen-handoffs-and-contract-changes) when
a change crosses one of these handoffs.
