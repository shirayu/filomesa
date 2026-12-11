import ts from "@typescript/typescript6";
import { isCli, runReportCli } from "../../../../lib/lint-runner";
import {
  collectFrontendExemptionInventoryFromProgram,
  collectFrontendExternalCandidateInventoryFromProgram,
  summarizeFrontendExemptions,
  summarizeFrontendExternalCandidates,
} from "./inventory";
import { loadSemanticTypesPolicy } from "./policy-guard";

export const buildReport = (rootDir: string = process.cwd()) => {
  const configPath = ts.findConfigFile(rootDir, ts.sys.fileExists, "tsconfig.json");
  if (!configPath) throw new Error("tsconfig.json was not found");
  const config = ts.readConfigFile(configPath, ts.sys.readFile);
  const parsed = ts.parseJsonConfigFileContent(config.config, ts.sys, rootDir);
  const program = ts.createProgram(parsed.fileNames, parsed.options);
  const checker = program.getTypeChecker();
  const policy = loadSemanticTypesPolicy(rootDir);

  const exemptions = collectFrontendExemptionInventoryFromProgram(rootDir, program, checker, policy);
  const externalCandidates = collectFrontendExternalCandidateInventoryFromProgram(rootDir, program, checker, policy);
  return {
    exemptions,
    externalCandidates,
    language: "typescript",
    summary: summarizeFrontendExemptions(exemptions),
    externalCandidateSummary: summarizeFrontendExternalCandidates(externalCandidates),
  };
};

if (isCli(import.meta.url)) void runReportCli(buildReport);
