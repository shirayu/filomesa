import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../../lib/lint-runner";
import { isCli, runCli } from "../../../../lib/lint-runner";
import {
  semanticTypesPolicySeparationProblems,
  validateClosedContractWideningConfig,
} from "../semantic-types-frontend/widening-boundary-config";
import { resolveBoundaryRegistry } from "../semantic-types-frontend/widening-boundary-registry";

export const DEFAULT_CONFIG_PATH = "config/policy/closed-contract-widening.json";
export const DEFAULT_SEMANTIC_TYPES_POLICY_PATH = "config/policy/semantic-types.json";

const issue = (file: string, message: string): Issue => ({ file, message });

const programForRoot = (rootDir: string): ts.Program | undefined => {
  const configPath = ts.findConfigFile(rootDir, ts.sys.fileExists, "tsconfig.json");
  if (!configPath) return undefined;
  const config = ts.readConfigFile(configPath, ts.sys.readFile);
  if (config.error) return undefined;
  const parsed = ts.parseJsonConfigFileContent(config.config, ts.sys, rootDir);
  return ts.createProgram(parsed.fileNames, parsed.options);
};

export const runCheckForValues = (
  configValue: unknown,
  semanticTypesPolicyValue: unknown,
  program: ts.Program | undefined,
  rootDir: string,
  configFile = DEFAULT_CONFIG_PATH,
  semanticTypesPolicyFile = DEFAULT_SEMANTIC_TYPES_POLICY_PATH,
): Issue[] => {
  const validation = validateClosedContractWideningConfig(configValue);
  const issues = [
    ...validation.problems.map((message) => issue(configFile, message)),
    ...semanticTypesPolicySeparationProblems(semanticTypesPolicyValue).map((message) =>
      issue(semanticTypesPolicyFile, message),
    ),
  ];
  if (!validation.config || issues.length > 0) return issues;
  if (!program)
    return [...issues, issue(configFile, "TypeScript program is unavailable for stale selector validation")];
  const resolution = resolveBoundaryRegistry(validation.config, program, rootDir);
  return resolution.kind === "invalid"
    ? [...issues, ...resolution.problems.map((message) => issue(configFile, message))]
    : issues;
};

const readJson = (file: string): unknown => JSON.parse(fs.readFileSync(file, "utf8"));

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const configFile = path.join(rootDir, DEFAULT_CONFIG_PATH);
  const semanticTypesPolicyFile = path.join(rootDir, DEFAULT_SEMANTIC_TYPES_POLICY_PATH);
  try {
    return runCheckForValues(readJson(configFile), readJson(semanticTypesPolicyFile), programForRoot(rootDir), rootDir);
  } catch (error) {
    return [
      issue(DEFAULT_CONFIG_PATH, `config load failed: ${error instanceof Error ? error.message : String(error)}`),
    ];
  }
};

if (isCli(import.meta.url)) void runCli(runCheck, "Closed contract widening policy is valid.");
