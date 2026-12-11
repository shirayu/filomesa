import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import type { Issue } from "../../../../lib/lint-runner";
import { isCli, runCli } from "../../../../lib/lint-runner";
import { RESOLVER_INVENTORY_ROWS } from "./inventory";
import { INTENTIONALLY_UNUSED_BOUNDARY_METADATA_UNAVAILABLE_REASONS } from "./inventory-required";
import { renderScopeReferenceMarkdown } from "./render-scope-reference";

export const DEFAULT_SCOPE_REFERENCE_PATH = "docs/cross-cutting/closed-contract-widening/scope-reference.md";

export const expectedScopeReferenceContent = (): string =>
  renderScopeReferenceMarkdown(RESOLVER_INVENTORY_ROWS, INTENTIONALLY_UNUSED_BOUNDARY_METADATA_UNAVAILABLE_REASONS);

export const runCheckForContent = (actual: string | undefined, path: string): Issue[] => {
  if (actual === undefined) {
    return [{ file: path, message: "generated artifact is missing; run task build:setup:generate" }];
  }
  return actual === expectedScopeReferenceContent()
    ? []
    : [{ file: path, message: "generated artifact is stale; run task build:setup:generate" }];
};

export const runCheck = (path: string = DEFAULT_SCOPE_REFERENCE_PATH): Issue[] =>
  runCheckForContent(existsSync(path) ? readFileSync(path, "utf-8") : undefined, path);

const generate = (path: string = DEFAULT_SCOPE_REFERENCE_PATH): void => {
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, expectedScopeReferenceContent(), "utf-8");
  console.log(`Generated ${path}`);
};

const outputPathArg = (): string | undefined => {
  const flagIndex = process.argv.indexOf("--output-path");
  return flagIndex === -1 ? undefined : process.argv[flagIndex + 1];
};

if (isCli(import.meta.url)) {
  const outputPath = outputPathArg() ?? DEFAULT_SCOPE_REFERENCE_PATH;
  if (process.argv.includes("--generate")) {
    generate(outputPath);
  } else {
    void runCli(() => runCheck(outputPath), "Closed contract widening scope reference is up to date.");
  }
}
