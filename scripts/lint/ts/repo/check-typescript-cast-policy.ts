import { type Issue, isCli, runCli } from "../../../lib/lint-runner";
import { scanTypeScriptDoubleAssertions } from "../../../packages/cast_inventory/double_assertions";
import type { TypeScriptSite } from "../../../packages/cast_inventory/models";
import {
  createTypeScriptProgramScan,
  extractTypeScriptSitesFromScan,
  TYPESCRIPT_ROOTS,
} from "../../../packages/cast_inventory/typescript";
import { validateTypeScriptPolicy } from "../../../packages/cast_inventory/typescript_policy";
import { validateDoubleAssertionSites } from "../../../packages/cast_policy/double_assertion_policy";

const CHECK_FILE = "scripts/lint/ts/repo/check-typescript-cast-policy.ts";

const toPolicyRow = (row: TypeScriptSite) => ({
  id: row.id,
  category: row.category,
  owner_item: row.ownerItem,
  disposition: row.disposition,
  target_resolution: row.targetResolution,
});

export const runCheck = (rootDir = process.cwd()): Issue[] => {
  try {
    const programScan = createTypeScriptProgramScan(rootDir);
    const sites = extractTypeScriptSitesFromScan(programScan);
    const rows = sites.map(toPolicyRow);
    const doubleAssertions = scanTypeScriptDoubleAssertions(rootDir, TYPESCRIPT_ROOTS, programScan);
    return [...validateTypeScriptPolicy(rows), ...validateDoubleAssertionSites(doubleAssertions, rootDir)].map(
      (message) => ({
        file: CHECK_FILE,
        message,
      }),
    );
  } catch (error) {
    return [{ file: CHECK_FILE, message: `unable to inspect live TypeScript source: ${String(error)}` }];
  }
};

if (isCli(import.meta.url)) {
  void runCli(() => runCheck(), "TypeScript cast policy is valid.");
}
