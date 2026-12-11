import fs from "node:fs/promises";
import path from "node:path";
import type { TSESTree } from "@typescript-eslint/typescript-estree";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { getJsxName, parseSource, traverse } from "./page-template-ast";

const APPROVED_COMPONENTS = [
  {
    name: "AdminSettingsPageTemplate",
    importPath: "@/components/layout/admin-settings-page-template",
  },
  {
    name: "AdminMediaPageTemplate",
    importPath: "@/features/admin-media/components/AdminMediaPageTemplate",
  },
] as const;

const APPROVED_BACK_LINK_FACTORY = {
  name: "getAdminDashboardBackLink",
  importPath: "@/components/layout/page-templates",
} as const;

const PAGE_TEMPLATE_IMPORT_PATH = "@/components/layout/page-templates";

const isAdminPageFile = (relativePath: string): boolean =>
  relativePath.startsWith("frontend/src/pages/admin/") &&
  relativePath.endsWith(".tsx") &&
  !relativePath.includes("__tests__") &&
  !relativePath.includes(".test.");

const isAdminDashboardPage = (relativePath: string): boolean => relativePath === "frontend/src/pages/admin/root.tsx";

const collectAdminPageFiles = async (rootDir: string): Promise<string[]> => {
  const adminPagesDir = path.join(rootDir, "frontend", "src", "pages", "admin");
  const files: string[] = [];

  const walk = async (dir: string): Promise<void> => {
    const entries = await fs.readdir(dir, { withFileTypes: true });
    for (const entry of entries) {
      const fullPath = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        await walk(fullPath);
      } else if (entry.isFile()) {
        files.push(fullPath);
      }
    }
  };

  await walk(adminPagesDir);
  return files;
};

const isRedirectOnlyPage = (content: string): boolean => {
  // regex: justified - parses repository source for repository analysis or contract tooling
  const returnStatements = content.match(/return\s*\(?\s*<[A-Za-z][^>]*>/g) ?? [];
  if (returnStatements.length === 0) return false;
  // regex: justified - parses repository source for repository analysis or contract tooling
  const allReturnsAreNavigate = returnStatements.every((statement) => /return\s*\(?\s*<Navigate[\s/>]/.test(statement));
  // regex: justified - parses repository source for repository analysis or contract tooling
  const hasOtherJsxTags = /<(?!Navigate[\s/>])[A-Za-z]/.test(content);
  return allReturnsAreNavigate && !hasOtherJsxTags;
};

const getImportedPageTemplateNames = (ast: TSESTree.Program): ReadonlySet<string> => {
  const names = new Set<string>();
  for (const statement of ast.body) {
    if (statement.type !== "ImportDeclaration" || statement.source.value !== PAGE_TEMPLATE_IMPORT_PATH) continue;
    for (const specifier of statement.specifiers) {
      if (specifier.type !== "ImportSpecifier") continue;
      const importedName =
        specifier.imported.type === "Identifier" ? specifier.imported.name : specifier.imported.value;
      if (importedName.endsWith("PageTemplate")) {
        names.add(specifier.local.name);
      }
    }
  }
  return names;
};

const getPageTemplateElements = (
  ast: TSESTree.Program,
  importedPageTemplateNames: ReadonlySet<string>,
): TSESTree.JSXElement[] => {
  const templates: TSESTree.JSXElement[] = [];
  traverse(ast, (node) => {
    if (node.type !== "JSXElement") return;
    const name = getJsxName(node.openingElement.name);
    if (name && importedPageTemplateNames.has(name)) {
      templates.push(node);
    }
  });
  return templates;
};

const hasBackLinkAttribute = (element: TSESTree.JSXElement): boolean =>
  element.openingElement.attributes.some(
    (attribute) => attribute.type === "JSXAttribute" && attribute.name.name === "backLink",
  );

const checkFile = async (rootDir: string, filePath: string): Promise<Issue | null> => {
  const relativePath = path.relative(rootDir, filePath).replaceAll(path.sep, "/");
  if (!isAdminPageFile(relativePath) || isAdminDashboardPage(relativePath)) return null;

  const content = await fs.readFile(filePath, "utf8");
  if (isRedirectOnlyPage(content)) return null;

  const ast = parseSource(content, filePath);
  const importedPageTemplateNames = getImportedPageTemplateNames(ast);
  const pageTemplates = getPageTemplateElements(ast, importedPageTemplateNames);
  const missingBackLink = pageTemplates.filter((template) => !hasBackLinkAttribute(template));
  if (missingBackLink.length > 0) {
    return {
      file: relativePath,
      line: missingBackLink[0]?.openingElement.loc?.start.line,
      message: "Every admin page template branch must pass an admin dashboard backLink.",
    };
  }

  const hasApprovedLink = APPROVED_COMPONENTS.some((component) => {
    // regex: justified - parses repository source for repository analysis or contract tooling
    const hasImport = new RegExp(
      `import\\s+\\{[^}]*${component.name}[^}]*\\}\\s+from\\s+["']${component.importPath}["']`,
      "m",
    ).test(content);
    // regex: justified - parses repository source for repository analysis or contract tooling
    const hasUsage = new RegExp(`<${component.name}[\\s/>]`).test(content);
    return hasImport && hasUsage;
  });

  // regex: justified - parses repository source for repository analysis or contract tooling
  const hasBackLinkFactoryImport = new RegExp(
    `import\\s+\\{[^}]*${APPROVED_BACK_LINK_FACTORY.name}[^}]*\\}\\s+from\\s+["']${APPROVED_BACK_LINK_FACTORY.importPath}["']`,
    "m",
  ).test(content);
  // regex: justified - parses repository source for repository analysis or contract tooling
  const hasBackLinkFactoryUsage = /getAdminDashboardBackLink\(/m.test(content);

  if (hasApprovedLink || (hasBackLinkFactoryImport && hasBackLinkFactoryUsage)) return null;

  return {
    file: relativePath,
    message:
      "Admin pages must pass getAdminDashboardBackLink(...) to the page template backLink prop, or use an approved admin layout that owns it.",
  };
};

export const runCheck = async (rootDir: string = process.cwd()): Promise<Issue[]> => {
  const files = await collectAdminPageFiles(rootDir);
  const issues = await Promise.all(files.map((filePath) => checkFile(rootDir, filePath)));
  return issues.filter((issue): issue is Issue => issue !== null);
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "All admin pages link back to the Admin Dashboard.");
}
