import type { Issue } from "../../../../lib/lint-runner";
import { isCli, runCli } from "../../../../lib/lint-runner";
import {
  BOUNDARY_METADATA_UNAVAILABLE_REASONS,
  RESOLVER_MATRIX_CLASSIFICATIONS,
  TARGET_REJECTION_REASONS,
} from "./contracts.gen";
import { deriveStageExpectations } from "./derive-stage-expectations";
import {
  CANDIDATE_FIELD_KEYS,
  type CandidateFieldKey,
  RESOLVER_INVENTORY_ROWS,
  type ResolverInventoryRow,
} from "./inventory";
import {
  INTENTIONALLY_CHANGED_AUDIT_SCENARIO_SOURCES,
  INTENTIONALLY_REMOVED_AUDIT_SCENARIOS,
  INTENTIONALLY_UNUSED_BOUNDARY_METADATA_UNAVAILABLE_REASONS,
  REQUIRED_AUDIT_SCENARIO_ROWS,
  type RequiredAuditScenario,
} from "./inventory-required";

const FILE = "scripts/lint/ts/contracts/closed-contract-widening-inventory.ts";

const issue = (message: string): Issue => ({ file: FILE, message });

const unique = <T>(values: readonly T[]): T[] => [...new Set(values)];

const sorted = <T extends string>(values: Iterable<T>): T[] =>
  [...values].sort((left, right) => left.localeCompare(right));

const sameSet = (actual: readonly string[], expected: readonly string[]): boolean =>
  actual.length === expected.length && actual.every((value, index) => value === expected[index]);

const expectSet = (name: string, actualValues: Iterable<string>, expectedValues: Iterable<string>): Issue[] => {
  const actual = sorted(new Set(actualValues));
  const expected = sorted(new Set(expectedValues));
  return sameSet(actual, expected)
    ? []
    : [issue(`${name} mismatch: expected [${expected.join(", ")}], actual [${actual.join(", ")}]`)];
};

const duplicateValues = (values: readonly string[]): string[] => {
  const seen = new Set<string>();
  const duplicates = new Set<string>();
  for (const value of values) {
    if (seen.has(value)) {
      duplicates.add(value);
    } else {
      seen.add(value);
    }
  }
  return sorted(duplicates);
};

const expectUnique = (name: string, values: readonly string[]): Issue[] => {
  const duplicates = duplicateValues(values);
  return duplicates.length === 0 ? [] : [issue(`${name} contains duplicate values: [${duplicates.join(", ")}]`)];
};

const optionalValue = (value: string | undefined): string => value ?? "";

const expectationReason = (row: ResolverInventoryRow): string =>
  row.expectation.kind === "rejected" || row.expectation.kind === "out_of_scope" ? row.expectation.reason : "";

const expectationOrigin = (row: ResolverInventoryRow): string =>
  row.expectation.kind === "supported_candidate" || row.expectation.kind === "metadata_unavailable"
    ? row.expectation.origin
    : "";

const expectationUnavailableReason = (row: ResolverInventoryRow): string =>
  row.expectation.kind === "metadata_unavailable" ? row.expectation.unavailableReason : "";

const expectationCandidateContract = (row: ResolverInventoryRow) =>
  row.expectation.kind === "supported_candidate" || row.expectation.kind === "metadata_unavailable"
    ? row.expectation.candidateContract
    : undefined;

/**
 * Flat identity used only to check actual rows against the independent
 * `REQUIRED_AUDIT_SCENARIO_ROWS` oracle. This deliberately covers `scenario` +
 * `expectation` (+ its candidate contract) plus two `stageExpectations` fields, not
 * all of `stageExpectations`.
 *
 * `stageExpectations` is not independent data: `checkStageExpectationsAreDerived()`
 * below verifies every actual row's `stageExpectations` equals
 * `deriveStageExpectations(scenario, expectation)` byte-for-byte. That invariant
 * alone does not prove `deriveStageExpectations()` computes the right value though -
 * a check that only recomputes the same derivation and compares the result to
 * itself is an invariant check, not independent validation. So this identity also
 * includes the two non-trivial branches of
 * `deriveStageExpectations()` (`sourceForSyntax()` for `rejected` rows,
 * `decisionReasonForOutOfScope()` for `out_of_scope` rows), read from the row's
 * actual stored `stageExpectations` rather than recomputed, and compares them
 * against independently transcribed expected values
 * (`RequiredAuditScenario.expectedExtractorSource` /
 * `expectedDecisionReason`). Every other `stageExpectations` field is either a
 * constant for its expectation kind or already pinned by a field already in this
 * identity (for example `supported_candidate` / `metadata_unavailable` extractor
 * source always equals `candidateContract.destination`), so it needs no separate
 * entry here; see `required_scenario_models.py` for the full accounting.
 */
const requiredScenarioReasonOrOrigin = (row: ResolverInventoryRow): string => {
  if (row.expectation.kind === "metadata_unavailable") return expectationUnavailableReason(row);
  if (row.expectation.kind === "supported_candidate") return expectationOrigin(row);
  return expectationReason(row);
};

const sortedFields = (fields: readonly string[]): string => [...fields].sort((a, b) => a.localeCompare(b)).join(",");

const sortedSources = (sources: readonly string[]): string[] => sorted(sources);

const formatSources = (sources: readonly string[]): string => `[${sortedSources(sources).join(", ")}]`;

const actualExtractorSource = (row: ResolverInventoryRow): string => {
  const { extractor } = row.stageExpectations;
  return extractor.kind === "evidence_expected" ? extractor.source : "";
};

const actualDecisionReason = (row: ResolverInventoryRow): string => {
  const { decision } = row.stageExpectations;
  return decision.kind === "no_issue_expected" ? decision.reason : "";
};

const requiredScenarioIdentityFromRow = (row: ResolverInventoryRow): string => {
  const expectationContract = expectationCandidateContract(row);
  return [
    row.scenario.id,
    row.scenario.caseKind,
    row.scenario.declarationOrigin,
    row.scenario.syntax,
    row.scenario.targetGraph,
    row.expectation.kind,
    row.expectation.classification,
    requiredScenarioReasonOrOrigin(row),
    optionalValue(expectationContract?.destination),
    optionalValue(expectationContract?.boundary),
    optionalValue(expectationContract?.payloadSource),
    sortedFields(expectationContract?.requiredCandidateFields ?? []),
    row.expectation.kind === "rejected" ? actualExtractorSource(row) : "",
    row.expectation.kind === "out_of_scope" ? actualDecisionReason(row) : "",
  ].join("|");
};

const requiredScenarioIdentityFromRequired = (scenario: RequiredAuditScenario): string =>
  [
    scenario.id,
    scenario.caseKind,
    scenario.declarationOrigin,
    scenario.syntax,
    scenario.targetGraph,
    scenario.expectationKind,
    scenario.classification,
    scenario.reasonOrOrigin,
    scenario.contractDestination,
    scenario.contractBoundary,
    scenario.contractPayloadSource,
    sortedFields(scenario.requiredCandidateFields),
    scenario.expectationKind === "rejected" ? scenario.expectedExtractorSource : "",
    scenario.expectationKind === "out_of_scope" ? scenario.expectedDecisionReason : "",
  ].join("|");

export const consumeCandidateFieldKey = (key: CandidateFieldKey): CandidateFieldKey => {
  switch (key) {
    case "expression":
    case "label":
    case "target.source":
    case "target.type":
    case "target.typeNode":
    case "target.declaration":
    case "origin":
    case "evidence.owner":
    case "evidence.leaf":
    case "boundaryMetadata.exact":
    case "boundaryMetadata.unavailable":
    case "boundaryMetadata.metadata.parameterDeclaration":
    case "boundaryMetadata.metadata.propertyDeclaration":
    case "boundaryMetadata.metadata.propDeclaration":
    case "boundaryMetadata.metadata.componentDeclaration":
      return key;
  }
};

const expectationClassification = (row: ResolverInventoryRow): string => row.expectation.classification;

type UnusedBoundaryMetadataUnavailableReason =
  (typeof INTENTIONALLY_UNUSED_BOUNDARY_METADATA_UNAVAILABLE_REASONS)[number];

const checkGeneratedVocabularyConsumption = (
  rows: readonly ResolverInventoryRow[],
  unusedBoundaryMetadataUnavailableReasons: readonly UnusedBoundaryMetadataUnavailableReason[],
): Issue[] => [
  ...expectSet("resolver matrix classifications", rows.map(expectationClassification), RESOLVER_MATRIX_CLASSIFICATIONS),
  ...expectSet(
    "target rejection reasons",
    rows.flatMap((row) => (row.expectation.kind === "rejected" ? [row.expectation.reason] : [])),
    TARGET_REJECTION_REASONS,
  ),
  ...expectSet(
    "boundary metadata unavailable reasons",
    [
      ...rows.flatMap((row) =>
        row.expectation.kind === "metadata_unavailable" ? [row.expectation.unavailableReason] : [],
      ),
      ...unusedBoundaryMetadataUnavailableReasons.map((item) => item.reason),
    ],
    BOUNDARY_METADATA_UNAVAILABLE_REASONS,
  ),
  ...unusedBoundaryMetadataUnavailableReasons.flatMap((item) =>
    item.note.trim() ? [] : [issue(`${item.reason}: unused boundary metadata unavailable reasons need a note`)],
  ),
];

const checkRequiredScenarioCoverage = (
  rows: readonly ResolverInventoryRow[],
  requiredScenarios: readonly RequiredAuditScenario[],
): Issue[] => {
  const removedIds = new Set(INTENTIONALLY_REMOVED_AUDIT_SCENARIOS.map((item) => item.id));
  const activeRequiredIdentities = requiredScenarios
    .filter((scenario) => !removedIds.has(scenario.id))
    .map(requiredScenarioIdentityFromRequired);
  const requiredScenarioIds = requiredScenarios.map((scenario) => scenario.id);
  return [
    ...expectUnique("required audit scenario ids", requiredScenarioIds),
    ...expectSet(
      "required audit scenario identities",
      rows.map(requiredScenarioIdentityFromRow),
      activeRequiredIdentities,
    ),
    ...expectSet(
      "removed audit scenario allowlist",
      INTENTIONALLY_REMOVED_AUDIT_SCENARIOS.map((item) => item.id),
      [],
    ),
    ...INTENTIONALLY_REMOVED_AUDIT_SCENARIOS.flatMap((item) =>
      item.reason.trim() ? [] : [issue(`${item.id}: removed audit scenario allowlist entries need a reason`)],
    ),
  ];
};

const checkAuditSourceTraceability = (
  rows: readonly ResolverInventoryRow[],
  requiredScenarios: readonly RequiredAuditScenario[],
  changedSources = INTENTIONALLY_CHANGED_AUDIT_SCENARIO_SOURCES,
): Issue[] => {
  const rowsById = new Map(rows.map((row) => [String(row.scenario.id), row]));
  const sourceOverrides = new Map(changedSources.map((item) => [item.id, item.expectedSources]));
  const issues: Issue[] = [];
  for (const item of changedSources) {
    if (!item.reason.trim()) {
      issues.push(issue(`${item.id}: audit source traceability allowlist entries need a reason`));
    }
  }
  for (const scenario of requiredScenarios) {
    const row = rowsById.get(scenario.id);
    if (!row) continue;
    const expectedSources = sourceOverrides.get(scenario.id) ?? scenario.expectedSources;
    if (!sameSet(sortedSources(row.scenario.sources), sortedSources(expectedSources))) {
      issues.push(
        issue(
          `${scenario.id}: audit source traceability mismatch: expected ${formatSources(expectedSources)}, ` +
            `actual ${formatSources(row.scenario.sources)}`,
        ),
      );
    }
  }
  return issues;
};

const checkCandidateFieldConsumption = (rows: readonly ResolverInventoryRow[]): Issue[] => {
  for (const key of CANDIDATE_FIELD_KEYS) consumeCandidateFieldKey(key);
  const used = new Set(
    rows.flatMap((row) => {
      const expectation = row.expectation;
      if (expectation.kind === "supported_candidate") return expectation.candidateContract.requiredCandidateFields;
      if (expectation.kind === "metadata_unavailable") return expectation.candidateContract.requiredCandidateFields;
      return [];
    }),
  );
  return expectSet("candidate field keys", used, CANDIDATE_FIELD_KEYS);
};

/**
 * `stageExpectations` must always equal what `scenario` + `expectation` mandate
 * (see `deriveStageExpectations()`). This is what makes it safe for the required
 * audit scenario oracle to freeze `scenario` + `expectation` only: as long as this
 * check holds, `stageExpectations` cannot silently drift away from that on the
 * actual inventory side.
 */
const checkStageExpectationsAreDerived = (rows: readonly ResolverInventoryRow[]): Issue[] =>
  rows.flatMap((row) => {
    const expected = deriveStageExpectations(row.scenario, row.expectation);
    return JSON.stringify(row.stageExpectations) === JSON.stringify(expected)
      ? []
      : [
          issue(
            `${row.scenario.id}: stageExpectations does not match scenario + expectation ` +
              `(expected ${JSON.stringify(expected)}, actual ${JSON.stringify(row.stageExpectations)})`,
          ),
        ];
  });

const semanticKey = (row: ResolverInventoryRow): string =>
  JSON.stringify({
    scenario: {
      caseKind: row.scenario.caseKind,
      declarationOrigin: row.scenario.declarationOrigin,
      syntax: row.scenario.syntax,
      targetGraph: row.scenario.targetGraph,
    },
    expectation: row.expectation,
    stageExpectations: row.stageExpectations,
  });

const checkSemanticDistinctness = (rows: readonly ResolverInventoryRow[]): Issue[] => {
  const seen = new Map<string, string>();
  const issues: Issue[] = [];
  for (const row of rows) {
    const key = semanticKey(row);
    const existing = seen.get(key);
    if (existing) {
      issues.push(issue(`${row.scenario.id}: contract-critical fields duplicate ${existing}`));
    } else {
      seen.set(key, row.scenario.id);
    }
  }
  return issues;
};

const checkDirectArrayTuplePolicy = (rows: readonly ResolverInventoryRow[]): Issue[] => {
  const arrayTupleRows = rows.filter((row) =>
    ["direct_concrete_array", "direct_concrete_tuple"].includes(row.scenario.targetGraph),
  );
  const issues: Issue[] = [];
  for (const row of arrayTupleRows) {
    if (row.expectation.kind !== "rejected" || row.expectation.classification !== "future_rejection") {
      issues.push(issue(`${row.scenario.id}: direct array/tuple rows must remain future rejections`));
    }
    if (row.expectation.kind !== "rejected" || row.expectation.reason !== "future_direct_concrete_container_target") {
      issues.push(issue(`${row.scenario.id}: direct array/tuple rows need the concrete container rejection reason`));
    }
    if (
      row.stageExpectations.facts.kind !== "no_facts_expected" ||
      row.stageExpectations.facts.reason !== "no_candidate"
    ) {
      issues.push(issue(`${row.scenario.id}: direct array/tuple rows must not produce facts`));
    }
  }
  return issues;
};

export const runCheckForRows = (
  rows: readonly ResolverInventoryRow[],
  requiredScenarios: readonly RequiredAuditScenario[] = REQUIRED_AUDIT_SCENARIO_ROWS,
  changedSources = INTENTIONALLY_CHANGED_AUDIT_SCENARIO_SOURCES,
  unusedBoundaryMetadataUnavailableReasons = INTENTIONALLY_UNUSED_BOUNDARY_METADATA_UNAVAILABLE_REASONS,
): Issue[] => {
  const ids = rows.map((row) => row.scenario.id);
  return [
    ...expectSet("unique row ids", ids, unique(ids)),
    ...checkRequiredScenarioCoverage(rows, requiredScenarios),
    ...checkAuditSourceTraceability(rows, requiredScenarios, changedSources),
    ...checkGeneratedVocabularyConsumption(rows, unusedBoundaryMetadataUnavailableReasons),
    ...checkCandidateFieldConsumption(rows),
    ...checkStageExpectationsAreDerived(rows),
    ...checkSemanticDistinctness(rows),
    ...checkDirectArrayTuplePolicy(rows),
  ];
};

export const runCheck = (): Issue[] => runCheckForRows(RESOLVER_INVENTORY_ROWS);

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Closed contract widening inventory is valid.");
}
