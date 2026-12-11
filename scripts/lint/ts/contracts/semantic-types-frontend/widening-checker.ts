import fs from "node:fs";
import path from "node:path";
import type ts from "@typescript/typescript6";
import type { Issue } from "../../../../lib/lint-runner";
import { CLOSED_CONTRACT_BOUNDARY_EXEMPTION } from "../closed-contract-widening/contracts.gen";
import { exemptionDirectives, exemptionFor, issueAt, issueAtPosition } from "./shared";
import {
  type BoundaryRegistry,
  boundaryRegistryMatchForCandidate,
  type ContractSourceRegistry,
  contractSourceRegistryForProgram,
  scanExpressionWideningCandidates,
  wideningFactsForCandidate,
} from "./widening";
import {
  type ClosedContractWideningConfig,
  validateClosedContractWideningConfig,
  validReason,
} from "./widening-boundary-config";
import { resolveBoundaryRegistry } from "./widening-boundary-registry";
import { wideningDecisionForCandidate } from "./widening-decision";

const CCW_CONFIG_PATH = "config/policy/closed-contract-widening.json";

export interface CcwDecisionContext {
  readonly diagnosticMessage: ClosedContractWideningConfig["diagnostic_codes"]["CCW000"];
  readonly registry: BoundaryRegistry;
  readonly sourceRegistry: ContractSourceRegistry;
  readonly reasonPolicy: ClosedContractWideningConfig["exemption_reasons"];
}

export const ccwContextForProgram = (
  rootDir: string,
  program: ts.Program,
  checker: ts.TypeChecker,
): CcwDecisionContext | undefined => {
  const configFile = path.join(rootDir, CCW_CONFIG_PATH);
  if (!fs.existsSync(configFile)) return undefined;
  let configValue: unknown;
  try {
    configValue = JSON.parse(fs.readFileSync(configFile, "utf8"));
  } catch {
    return undefined;
  }
  const validation = validateClosedContractWideningConfig(configValue);
  if (!validation.config) return undefined;
  const resolution = resolveBoundaryRegistry(validation.config, program, rootDir);
  if (resolution.kind !== "valid") return undefined;
  return {
    diagnosticMessage: validation.config.diagnostic_codes.CCW000,
    registry: resolution.registry,
    sourceRegistry: contractSourceRegistryForProgram(program, checker),
    reasonPolicy: validation.config.exemption_reasons,
  };
};

export const checkCcwUsage = (
  sourceFile: ts.SourceFile,
  checker: ts.TypeChecker,
  program: ts.Program,
  ccw: CcwDecisionContext | undefined,
): Issue[] => {
  const issues: Issue[] = [];
  if (!ccw) return issues;
  const usedExemptions = new Set<number>();
  const candidates = scanExpressionWideningCandidates(sourceFile, { checker, program });
  for (const candidate of candidates) {
    const facts = wideningFactsForCandidate(candidate, { checker, program, registry: ccw.sourceRegistry });
    const boundaryMatch = boundaryRegistryMatchForCandidate(candidate, ccw.registry);
    const exemption = exemptionFor(sourceFile, candidate.expression, CLOSED_CONTRACT_BOUNDARY_EXEMPTION);
    const isExempt = Boolean(exemption?.validPosition && validReason(exemption.reason, ccw.reasonPolicy));
    const decision = wideningDecisionForCandidate(facts, boundaryMatch, isExempt);
    if (isExempt && decision.kind === "no_issue" && decision.reason === "exemption" && exemption) {
      usedExemptions.add(exemption.start);
    }
    if (decision.kind === "issue") {
      issues.push(issueAt(sourceFile, candidate.expression, `CCW000: ${ccw.diagnosticMessage}`));
    }
  }
  for (const directive of exemptionDirectives(sourceFile, CLOSED_CONTRACT_BOUNDARY_EXEMPTION)) {
    if (usedExemptions.has(directive.start)) continue;
    const detail = !validReason(directive.reason, ccw.reasonPolicy)
      ? "reason is missing, too short, or contains a forbidden term"
      : "exemption is unused or misplaced";
    issues.push(issueAtPosition(sourceFile, directive.start, `CCW001: ${detail}`));
  }
  return issues;
};
