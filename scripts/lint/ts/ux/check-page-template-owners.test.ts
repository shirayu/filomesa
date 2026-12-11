import fs from "node:fs";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-page-template";
import { cleanupTempPageTemplateProjects, createTempPageTemplateProject } from "./check-page-template-test-utils";

describe("check-page-template owner templates", () => {
  afterEach(() => {
    cleanupTempPageTemplateProjects();
  });

  it("passes when a page delegates to an approved tabbed template owner", async () => {
    const { dir, pagesDir } = createTempPageTemplateProject();
    const featureDir = path.join(dir, "frontend", "src", "features", "models", "components");
    fs.mkdirSync(featureDir, { recursive: true });
    fs.writeFileSync(
      path.join(featureDir, "ModelManagementPageTemplate.tsx"),
      `
import { TabbedPageTemplate } from "@/components/layout/page-templates";

const ModelManagementPageTemplateContent = ({ children }: { children: React.ReactNode }) => {
  return <TabbedPageTemplate>{children}</TabbedPageTemplate>;
};

export const ModelManagementPageTemplate = ({ children }: { children: React.ReactNode }) => {
  return <ModelManagementPageTemplateContent>{children}</ModelManagementPageTemplateContent>;
};
      `,
      "utf8",
    );
    const modelsDir = path.join(pagesDir, "models");
    fs.mkdirSync(modelsDir, { recursive: true });
    fs.writeFileSync(
      path.join(modelsDir, "root.tsx"),
      `
import { ModelManagementPageTemplate } from "@/features/models/components/ModelManagementPageTemplate";

export const ModelsPage = () => {
  return <ModelManagementPageTemplate activeTab="models">Models</ModelManagementPageTemplate>;
};
      `,
      "utf8",
    );

    await expect(runCheck(dir)).resolves.toHaveLength(0);
  });

  it("passes when a page delegates through an attribute-less external provider wrapper", async () => {
    const { dir, pagesDir } = createTempPageTemplateProject();
    const hooksDir = path.join(dir, "frontend", "src", "features", "models", "hooks");
    fs.mkdirSync(hooksDir, { recursive: true });
    fs.writeFileSync(
      path.join(hooksDir, "useModelCatalog.tsx"),
      `
export const ModelCatalogProvider = ({ children }: { children: React.ReactNode }) => {
  return <div>{children}</div>;
};
      `,
      "utf8",
    );
    const featureDir = path.join(dir, "frontend", "src", "features", "models", "components");
    fs.mkdirSync(featureDir, { recursive: true });
    fs.writeFileSync(
      path.join(featureDir, "ModelManagementPageTemplate.tsx"),
      `
import { TabbedPageTemplate } from "@/components/layout/page-templates";
import { ModelCatalogProvider } from "../hooks/useModelCatalog";

const ModelManagementPageTemplateContent = ({ children }: { children: React.ReactNode }) => {
  return <TabbedPageTemplate>{children}</TabbedPageTemplate>;
};

export const ModelManagementPageTemplate = ({ children }: { children: React.ReactNode }) => {
  return (
    <ModelCatalogProvider>
      <ModelManagementPageTemplateContent>{children}</ModelManagementPageTemplateContent>
    </ModelCatalogProvider>
  );
};
      `,
      "utf8",
    );
    const modelsDir = path.join(pagesDir, "models");
    fs.mkdirSync(modelsDir, { recursive: true });
    fs.writeFileSync(
      path.join(modelsDir, "root.tsx"),
      `
import { ModelManagementPageTemplate } from "@/features/models/components/ModelManagementPageTemplate";

export const ModelsPage = () => {
  return <ModelManagementPageTemplate activeTab="models">Models</ModelManagementPageTemplate>;
};
      `,
      "utf8",
    );

    await expect(runCheck(dir)).resolves.toHaveLength(0);
  });

  it("fails when a page template wrapper is wrapped in an attribute-less div", async () => {
    const { dir, pagesDir } = createTempPageTemplateProject();
    const featureFile = path.join(
      dir,
      "frontend",
      "src",
      "features",
      "models",
      "components",
      "ModelManagementPageTemplate.tsx",
    );
    fs.mkdirSync(path.dirname(featureFile), { recursive: true });
    fs.writeFileSync(
      featureFile,
      'import { TabbedPageTemplate } from "@/components/layout/page-templates"; export const ModelManagementPageTemplate = ({ children }: { children: React.ReactNode }) => <div><TabbedPageTemplate>{children}</TabbedPageTemplate></div>;',
      "utf8",
    );
    const modelsDir = path.join(pagesDir, "models");
    fs.mkdirSync(modelsDir, { recursive: true });
    fs.writeFileSync(
      path.join(modelsDir, "root.tsx"),
      'import { ModelManagementPageTemplate } from "@/features/models/components/ModelManagementPageTemplate"; export const ModelsPage = () => <ModelManagementPageTemplate activeTab="models">Models</ModelManagementPageTemplate>;',
      "utf8",
    );
    const issues = await runCheck(dir);
    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("approved page template");
  });

  it("fails when a page template wrapper only contains an approved template as a descendant", async () => {
    const { dir, pagesDir } = createTempPageTemplateProject();
    const featureFile = path.join(
      dir,
      "frontend",
      "src",
      "features",
      "models",
      "components",
      "ModelManagementPageTemplate.tsx",
    );
    fs.mkdirSync(path.dirname(featureFile), { recursive: true });
    fs.writeFileSync(
      featureFile,
      'import { TabbedPageTemplate } from "@/components/layout/page-templates"; export const ModelManagementPageTemplate = ({ children }: { children: React.ReactNode }) => <div className="p-6"><TabbedPageTemplate>{children}</TabbedPageTemplate></div>;',
      "utf8",
    );
    const modelsDir = path.join(pagesDir, "models");
    fs.mkdirSync(modelsDir, { recursive: true });
    fs.writeFileSync(
      path.join(modelsDir, "root.tsx"),
      'import { ModelManagementPageTemplate } from "@/features/models/components/ModelManagementPageTemplate"; export const ModelsPage = () => <ModelManagementPageTemplate activeTab="models">Models</ModelManagementPageTemplate>;',
      "utf8",
    );
    const issues = await runCheck(dir);
    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("approved page template");
  });
});
