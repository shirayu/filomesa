import fs from "node:fs/promises";
import path from "node:path";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";

interface PageFile {
  filePath: string;
  hasPageTitle: boolean;
  isTestFile: boolean;
}

/**
 * Check if a file is a custom hook (not a page component)
 */
function isCustomHook(filePath: string, content: string): boolean {
  const fileName = path.basename(filePath);
  // Files starting with 'use' are custom hooks
  if (fileName.startsWith("use")) {
    return true;
  }
  // Files that only export hooks (export function use...)
  // regex: justified - parses repository source for repository analysis or contract tooling
  return /export\s+(const|function)\s+use[A-Z]/.test(content);
}

/**
 * Check if a file is a redirect-only component
 */
function isRedirectComponent(content: string): boolean {
  // Components that only return null (redirect via useEffect)
  // regex: justified - parses repository source for repository analysis or contract tooling
  const hasReturnNull = /return\s+null\s*;/.test(content);
  // Components that only return Navigate component
  // regex: justified - parses repository source for repository analysis or contract tooling
  const hasNavigateReturn = /return\s+<Navigate\s/.test(content);

  return hasReturnNull || hasNavigateReturn;
}

/**
 * Check if a file uses usePageTitle hook
 */
async function checkFile(filePath: string): Promise<PageFile> {
  const content = await fs.readFile(filePath, "utf-8");
  const isTestFile = filePath.includes("__tests__") || filePath.includes(".test.");

  // Skip custom hooks and redirect-only components
  if (isCustomHook(filePath, content) || isRedirectComponent(content)) {
    return {
      filePath,
      hasPageTitle: true, // Mark as compliant (not applicable)
      isTestFile,
    };
  }

  // Check if usePageTitle is imported and used
  // regex: justified - parses repository source for repository analysis or contract tooling
  const hasImport = /import\s+{[^}]*usePageTitle[^}]*}\s+from/.test(content);
  // regex: justified - parses repository source for repository analysis or contract tooling
  const hasUsage = /usePageTitle\s*\(/.test(content);
  const hasPageTitle = hasImport && hasUsage;

  return {
    filePath,
    hasPageTitle,
    isTestFile,
  };
}

/**
 * Find all page component files (excluding test files)
 */
async function findPageFiles(pagesDir: string): Promise<string[]> {
  const files: string[] = [];

  async function walk(dir: string): Promise<void> {
    const entries = await fs.readdir(dir, { withFileTypes: true });

    for (const entry of entries) {
      const fullPath = path.join(dir, entry.name);

      if (entry.isDirectory()) {
        await walk(fullPath);
      } else if (entry.isFile() && entry.name.endsWith(".tsx")) {
        files.push(fullPath);
      }
    }
  }

  await walk(pagesDir);
  return files;
}

export const runCheck = async (
  pagesDir: string = path.join(process.cwd(), "frontend", "src", "pages"),
  rootDir: string = process.cwd(),
): Promise<Issue[]> => {
  await fs.access(pagesDir);
  const pageFiles = await findPageFiles(pagesDir);
  const results: PageFile[] = [];

  for (const filePath of pageFiles) {
    const result = await checkFile(filePath);
    results.push(result);
  }

  // Filter out test files and find violations
  const violations = results.filter((r) => !r.isTestFile && !r.hasPageTitle);
  return violations.map((violation) => ({
    file: path.relative(rootDir, violation.filePath),
    message: "Page component is missing usePageTitle.",
  }));
};

if (isCli(import.meta.url)) {
  void runCli(
    () => runCheck(process.argv[2] ? path.resolve(process.argv[2]) : undefined),
    "All page components use usePageTitle correctly.",
  );
}
