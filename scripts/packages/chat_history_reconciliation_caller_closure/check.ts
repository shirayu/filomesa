import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../lib/lint-runner";
import { collectRepositoryFiles } from "../../lib/repository-files";
import {
  CALLER_CLOSURE_INVENTORY,
  type CallerClosureRow,
  PORT_OWNER_FILE,
  RENDER_DRIVEN_SYNC_ENTRYPOINT_FILE,
} from "./inventory";

const TARGET_DIR = path.join("frontend", "src", "features", "chat");
const RAW_COMMIT_ACCESSOR = "commitAcceptedApplyRevision";
const EXACT_ACCEPTANCE_PORT_ACCESSOR = "commitExactAcceptedApplyRevision";

const toRepoRelative = (rootDir: string, filePath: string): string =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  path.relative(rootDir, filePath).replace(/\\/g, "/");

const isTestFile = (filePath: string): boolean =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  /(^|[\\/])__tests__([\\/])/.test(filePath) || /\.test(-[A-Za-z0-9_-]+)?\.(ts|tsx)$/.test(filePath);

const moduleSpecifierText = (moduleSpecifier: ts.Expression): string | undefined =>
  ts.isStringLiteralLike(moduleSpecifier) ? moduleSpecifier.text : undefined;

const importsNamedAccessorFromChatSaveCoordinator = (sourceFile: ts.SourceFile, accessorName: string): boolean => {
  let found = false;
  const visit = (node: ts.Node): void => {
    if (found) return;
    if (ts.isImportDeclaration(node) && node.importClause?.namedBindings) {
      const namedBindings = node.importClause.namedBindings;
      const specifierText = moduleSpecifierText(node.moduleSpecifier);
      if (
        specifierText?.includes("chatSaveCoordinator") &&
        ts.isNamedImports(namedBindings) &&
        namedBindings.elements.some((element) => (element.propertyName ?? element.name).text === accessorName)
      ) {
        found = true;
        return;
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  return found;
};

interface ScanResult {
  readonly exactAcceptancePortCallers: Set<string>;
  readonly rawCommitCallers: Set<string>;
}

/**
 * Scans production chat frontend source for two accessors imported from `chatSaveCoordinator`:
 * the shared exact-acceptance port (`commitExactAcceptedApplyRevision`, what Task 01-04's closed
 * caller set is required to route through) and the raw revision commit
 * (`commitAcceptedApplyRevision`, only the port's own owner file may import this directly). This
 * scan is only ever compared against the independently maintained `CALLER_CLOSURE_INVENTORY` oracle
 * below; it must never itself become the expected set (CLAUDE.md self-validation policy).
 */
const scanChatSaveCoordinatorCallers = (rootDir: string): ScanResult => {
  const files = collectRepositoryFiles([path.join(rootDir, TARGET_DIR)], { extensions: [".ts", ".tsx"] }).filter(
    (file) => !isTestFile(file),
  );
  const exactAcceptancePortCallers = new Set<string>();
  const rawCommitCallers = new Set<string>();
  for (const file of files) {
    const relative = toRepoRelative(rootDir, file);
    if (relative === PORT_OWNER_FILE) continue;
    const content = fs.readFileSync(file, "utf8");
    const sourceFile = ts.createSourceFile(file, content, ts.ScriptTarget.Latest, true);
    if (importsNamedAccessorFromChatSaveCoordinator(sourceFile, EXACT_ACCEPTANCE_PORT_ACCESSOR)) {
      exactAcceptancePortCallers.add(relative);
    }
    if (importsNamedAccessorFromChatSaveCoordinator(sourceFile, RAW_COMMIT_ACCESSOR)) {
      rawCommitCallers.add(relative);
    }
  }
  return { exactAcceptancePortCallers, rawCommitCallers };
};

const issue = (message: string): Issue => ({
  file: "scripts/packages/chat_history_reconciliation_caller_closure/inventory.ts",
  message,
});

/**
 * Compares the live production scan against the independently maintained inventory
 * (`source-inventory.md` A-01..A-05). Flags:
 * - a duplicate file across inventory rows;
 * - a file that imports the shared exact-acceptance port but has no inventory row (unknown caller);
 * - an inventory row whose file no longer imports the port (a stale expectation, since closure was
 *   either dropped or the file was moved/renamed);
 * - any production file other than the port's own owner file importing the raw
 *   `commitAcceptedApplyRevision` accessor at all, whether or not it also imports the port (a bypass
 *   of the exact-acceptance proof this task's closure requires).
 * It does not derive the expected set from either scan (CLAUDE.md self-validation policy).
 */
export const runCheck = (
  rootDir: string = process.cwd(),
  inventory: readonly CallerClosureRow[] = CALLER_CLOSURE_INVENTORY,
): Issue[] => {
  const issues: Issue[] = [];
  const { exactAcceptancePortCallers, rawCommitCallers } = scanChatSaveCoordinatorCallers(rootDir);
  const inventoryFiles = inventory.map((row) => row.file);

  const duplicates = inventoryFiles.filter((file, index) => inventoryFiles.indexOf(file) !== index);
  for (const duplicate of new Set(duplicates)) {
    issues.push(issue(`Duplicate accepted-apply caller inventory row for "${duplicate}".`));
  }

  for (const file of exactAcceptancePortCallers) {
    if (!inventoryFiles.includes(file)) {
      issues.push(
        issue(
          `Unknown accepted-apply caller "${file}" imports commitExactAcceptedApplyRevision but has no row ` +
            "in the closed caller-closure inventory. Add it to CALLER_CLOSURE_INVENTORY with its consumer, or " +
            "confirm the closure is already owned by an existing row before adding a new one.",
        ),
      );
    }
  }

  for (const row of inventory) {
    if (!exactAcceptancePortCallers.has(row.file)) {
      issues.push(
        issue(
          `Inventory row ${row.id} ("${row.file}") no longer imports commitExactAcceptedApplyRevision. Either ` +
            "the file moved/was renamed and the row is stale, or it regressed to a raw revision commit and " +
            "must be routed back through the shared exact-acceptance port.",
        ),
      );
    }
  }

  for (const file of rawCommitCallers) {
    issues.push(
      issue(
        `"${file}" imports commitAcceptedApplyRevision directly. Only ${PORT_OWNER_FILE} (the exact-acceptance ` +
          "port's own owner) may import that raw accessor; every other accepted-apply caller must route through " +
          "commitExactAcceptedApplyRevision so its identity is checked against the reconciliation facade's " +
          "exact context before it can commit.",
      ),
    );
  }

  // The render-driven sync entrypoint is documented as reaching the closed A-01..A-05 owners
  // indirectly (through applySettledHistory), never as a sixth direct caller of either accessor. If
  // it ever becomes one, that is a real caller-set change this inventory has not accounted for yet.
  if (
    exactAcceptancePortCallers.has(RENDER_DRIVEN_SYNC_ENTRYPOINT_FILE) ||
    rawCommitCallers.has(RENDER_DRIVEN_SYNC_ENTRYPOINT_FILE)
  ) {
    issues.push(
      issue(
        `${RENDER_DRIVEN_SYNC_ENTRYPOINT_FILE} now imports a chatSaveCoordinator accepted-apply accessor ` +
          "directly. It was documented as reaching the closed caller set only indirectly through " +
          "applySettledHistory; either add it to CALLER_CLOSURE_INVENTORY as a new direct caller, or route the " +
          "new call back through an already-covered owner instead.",
      ),
    );
  }

  return issues;
};
