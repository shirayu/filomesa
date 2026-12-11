import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const tempDirs: string[] = [];

export const createTempPageTemplateProject = (prefix = "page-template-") => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), prefix));
  const pagesDir = path.join(dir, "frontend", "src", "pages");
  const templatesDir = path.join(dir, "frontend", "src", "components", "layout");
  fs.mkdirSync(pagesDir, { recursive: true });
  fs.mkdirSync(templatesDir, { recursive: true });
  fs.writeFileSync(
    path.join(templatesDir, "page-templates.tsx"),
    `
export function DashboardPageTemplate({ children }: { children: React.ReactNode }) {
  return <main>{children}</main>;
}

export function ListPageTemplate({ children }: { children: React.ReactNode }) {
  return <main>{children}</main>;
}

export function SettingsFormPageTemplate({ children }: { children: React.ReactNode }) {
  return <main>{children}</main>;
}

export function TabbedPageTemplate({ children }: { children: React.ReactNode }) {
  return <main>{children}</main>;
}

export function PageTemplateSection({ children }: { children: React.ReactNode }) {
  return <section>{children}</section>;
}
    `,
    "utf8",
  );
  tempDirs.push(dir);
  return { dir, pagesDir };
};

export const cleanupTempPageTemplateProjects = () => {
  for (const dir of tempDirs) {
    fs.rmSync(dir, { recursive: true, force: true });
  }
  tempDirs.length = 0;
};
