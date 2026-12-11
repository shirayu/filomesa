/**
 * Closed inventory closure for the TypeScript `trivial-assert:ts` rule slice.
 *
 * Loads the shared assertion-quality inventory artifact and compares the
 * `trivial-assert:ts` rows against the current trivial expectation findings,
 * failing every bidirectional drift: an open (source assignment) row whose
 * finding disappeared, a closed row whose finding came back, or a finding
 * with no inventory row at all. Schema validation of the whole artifact is
 * owned by the Python closure checker, which parses every rule slice.
 *
 * A finding's identity is the ` > `-joined chain of enclosing `describe` /
 * `test` / `it` titles, so rows stay stable when lines move within a file.
 */

import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../lib/lint-runner";
import { runCheck as trivialExpectFindings } from "./trivial_expect";

const INVENTORY_RULE = "trivial-assert:ts";
const DEFAULT_INVENTORY_PATH = "config/lint/assertion-quality-inventory.json";
const MODULE_LEVEL_IDENTITY = "<module-level>";
const OPEN_DISPOSITION = "source_assignment";

export type InventoryRow = {
  row_id: string;
  rule: string;
  path: string;
  test_identity: string;
  disposition: string;
  disposition_owner: string;
  proof: string;
  promotion_eligible: boolean;
};

export const runCheck = (rootDir: string = process.cwd(), inventoryPath: string = DEFAULT_INVENTORY_PATH): Issue[] => {
  const loaded = loadInventory(rootDir, inventoryPath);
  if (!loaded.ok) {
    return loaded.issues;
  }
  const rows = loaded.rows.filter((row) => row.rule === INVENTORY_RULE);
  const findings = trivialExpectFindings(rootDir).map((issue) => ({
    issue,
    key: `${issue.file}|${identityFor(rootDir, issue)}`,
  }));
  const actualKeys = new Set(findings.map((found) => found.key));
  const issues: Issue[] = [];

  for (const row of rows) {
    const rowKey = rowKeyOf(row);
    const isOpen = row.disposition === OPEN_DISPOSITION;
    const reported = actualKeys.has(rowKey);
    if (isOpen && !reported) {
      issues.push({
        file: inventoryPath,
        line: 1,
        column: 1,
        message: `stale source assignment ${row.row_id}: ${INVENTORY_RULE} no longer reports ${row.path} ${row.test_identity}`,
      });
    }
    if (!isOpen && reported) {
      issues.push({
        file: row.path,
        line: 1,
        column: 1,
        message: `closed inventory row ${row.row_id} is reported again by ${INVENTORY_RULE}`,
      });
    }
  }

  const triagedKeys = new Set(rows.map((row) => rowKeyOf(row)));
  for (const found of findings) {
    if (!triagedKeys.has(found.key)) {
      issues.push({
        ...found.issue,
        message: `untriaged ${INVENTORY_RULE} finding; add a closed inventory row to ${inventoryPath}`,
      });
    }
  }
  return issues;
};

const rowKeyOf = (row: InventoryRow): string => `${row.path}|${row.test_identity}`;

type LoadedInventory = { ok: true; rows: InventoryRow[] } | { ok: false; issues: Issue[] };

const loadInventory = (rootDir: string, inventoryPath: string): LoadedInventory => {
  const absolutePath = path.join(rootDir, inventoryPath);
  if (!fs.existsSync(absolutePath)) {
    return {
      ok: false,
      issues: [{ file: inventoryPath, line: 1, column: 1, message: "assertion quality inventory is missing" }],
    };
  }
  let payload: unknown;
  try {
    payload = JSON.parse(fs.readFileSync(absolutePath, "utf8"));
  } catch (error) {
    return {
      ok: false,
      issues: [
        {
          file: inventoryPath,
          line: 1,
          column: 1,
          message: `invalid JSON: ${error instanceof Error ? error.message : String(error)}`,
        },
      ],
    };
  }
  const rows = (payload as { rows?: unknown }).rows;
  if (!Array.isArray(rows)) {
    return {
      ok: false,
      issues: [{ file: inventoryPath, line: 1, column: 1, message: "inventory rows must be an array" }],
    };
  }
  return { ok: true, rows: rows as InventoryRow[] };
};

export const identityFor = (rootDir: string, issue: Issue): string => {
  const filePath = path.join(rootDir, issue.file);
  let source: string;
  try {
    source = fs.readFileSync(filePath, "utf8");
  } catch {
    return MODULE_LEVEL_IDENTITY;
  }
  const sourceFile = ts.createSourceFile(filePath, source, ts.ScriptTarget.Latest, true);
  const offset = offsetOf(source, issue.line ?? 1, issue.column ?? 1);
  let node: ts.Node | undefined = deepestNodeAt(sourceFile, offset);
  const titles: string[] = [];
  while (node !== undefined) {
    if (ts.isCallExpression(node) && ts.isIdentifier(node.expression) && node.arguments.length > 0) {
      const name = node.expression.text;
      const title = node.arguments[0];
      if (
        (name === "describe" || name === "it" || name === "test") &&
        title !== undefined &&
        ts.isStringLiteralLike(title)
      ) {
        titles.unshift(title.text);
      }
    }
    node = node.parent;
  }
  return titles.length > 0 ? titles.join(" > ") : MODULE_LEVEL_IDENTITY;
};

const offsetOf = (source: string, line: number, column: number): number => {
  const lines = source.split("\n");
  let offset = 0;
  for (let index = 0; index < line - 1 && index < lines.length; index += 1) {
    offset += (lines[index]?.length ?? 0) + 1;
  }
  return offset + column - 1;
};

const deepestNodeAt = (root: ts.SourceFile, offset: number): ts.Node | undefined => {
  let deepest: ts.Node = root;
  const visit = (node: ts.Node): void => {
    if (node.getStart(root) <= offset && offset <= node.getEnd()) {
      deepest = node;
      ts.forEachChild(node, visit);
    }
  };
  visit(root);
  return deepest;
};
