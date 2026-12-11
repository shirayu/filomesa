import fs from "node:fs/promises";
import path from "node:path";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { FrontendArchitectureChecker } from "./frontend-architecture/checker.js";
import { formatViolations } from "./frontend-architecture/formatter.js";

export const runCheck = async (rootDir: string = process.cwd()): Promise<Issue[]> => {
  const frontendPath = path.join(rootDir, "frontend");
  await fs.access(frontendPath);
  const checker = new FrontendArchitectureChecker(frontendPath);
  await checker.checkAllFiles();
  return checker.getViolations().map((violation) => ({
    file: violation.filePath,
    line: violation.line,
    message: `${violation.violationType}: ${violation.importStatement}`,
  }));
};

async function main(): Promise<void> {
  const args = process.argv.slice(2);
  const frontendPath = args[0] ? path.resolve(args[0]) : path.join(process.cwd(), "frontend");
  await fs.access(frontendPath);
  const checker = new FrontendArchitectureChecker(frontendPath);
  await checker.checkAllFiles();
  formatViolations(
    checker.getViolations(),
    checker.getFeatureStats(),
    checker.getSubFeatureStats(),
    checker.getSharedUsageStats(),
    checker.getLayerStats(),
  );

  if (checker.hasViolations) {
    process.exit(1);
  }
}

if (isCli(import.meta.url)) {
  void runCli(async () => {
    await main();
    return [];
  }, "Frontend architecture check passed.");
}
